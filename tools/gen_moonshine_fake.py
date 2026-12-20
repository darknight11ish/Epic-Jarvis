"""Write two tiny STAND-IN models with Moonshine's exact inputs and outputs.

They are not a speech model. They exist so `MoonshineSpeechTest` can check,
on a plain JVM with no download, that the phone's port of Moonshine's decoding
loop (offline/speech/MoonshineSpeech.kt) feeds the merged decoder the way
Useful Sensors' own `MoonshineOnnxModel.generate` does:

  - step 0 runs with use_cache_branch = false and empty past_key_values of
    shape [0, 8, 1, 36];
  - every later step runs with use_cache_branch = true, the DECODER half of
    the cache taken from the step before, and the ENCODER half kept from
    step 0 (the merged graph hands back a placeholder there after step 0).

The stand-in decoder writes the next token from a table indexed by how many
steps its decoder cache has seen. If the host ever passes the placeholder
encoder half instead of step 0's, the index jumps past the table's real rows
and the output turns to garbage, which the test catches.

    python3 tools/gen_moonshine_fake.py <out-dir>
"""

import sys

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

LAYERS, HEADS, DIM, HIDDEN, VOCAB = 6, 8, 36, 288, 50
SCRIPT = [10, 11, 12, 2]  # tokens written at steps 0..3; 2 is </s>
GARBAGE = 40


def encoder(path):
    x = helper.make_tensor_value_info("input_values", TensorProto.FLOAT, [1, "n"])
    y = helper.make_tensor_value_info("last_hidden_state", TensorProto.FLOAT, [1, 1, HIDDEN])
    nodes = [
        helper.make_node("ReduceMean", ["input_values"], ["m"], keepdims=1),  # [1,1]
        helper.make_node("Expand", ["m", "shape"], ["last_hidden_state"]),
    ]
    shape = numpy_helper.from_array(np.array([1, 1, HIDDEN], dtype=np.int64), "shape")
    g = helper.make_graph(nodes, "fake_moonshine_encoder", [x], [y], [shape])
    save(g, path)


def decoder(path):
    kv = [HEADS, DIM]
    inputs = [
        helper.make_tensor_value_info("input_ids", TensorProto.INT64, [1, "s"]),
        helper.make_tensor_value_info("encoder_hidden_states", TensorProto.FLOAT, [1, "t", HIDDEN]),
        helper.make_tensor_value_info("use_cache_branch", TensorProto.BOOL, [1]),
    ]
    past = []
    for i in range(LAYERS):
        for a in ("decoder", "encoder"):
            for b in ("key", "value"):
                n = f"past_key_values.{i}.{a}.{b}"
                past.append(n)
                inputs.append(helper.make_tensor_value_info(n, TensorProto.FLOAT, ["b", HEADS, "p", DIM]))
    outputs = [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [1, 1, VOCAB])]
    for n in past:
        outputs.append(helper.make_tensor_value_info(n.replace("past_key_values.", "present."), TensorProto.FLOAT, ["b", HEADS, "p", DIM]))

    table = np.full((100, VOCAB), 0.0, dtype=np.float32)
    table[:, GARBAGE] = 1.0
    for row, tok in enumerate(SCRIPT):
        table[row, :] = 0.0
        table[row, tok] = 1.0
    inits = [
        numpy_helper.from_array(table, "table"),
        numpy_helper.from_array(np.ones((1, HEADS, 1, DIM), np.float32), "ones"),
        numpy_helper.from_array(np.zeros((1, HEADS, 1, DIM), np.float32), "zeros"),
        numpy_helper.from_array(np.full((1, HEADS, 1, DIM), 7.0, np.float32), "sevens"),
        numpy_helper.from_array(np.array(float(HEADS * DIM), np.float32), "cell"),
        numpy_helper.from_array(np.array(7.0, np.float32), "seven"),
        numpy_helper.from_array(np.array(10.0, np.float32), "hundred"),
        numpy_helper.from_array(np.array([1, 1, VOCAB], np.int64), "lshape"),
        numpy_helper.from_array(np.array([], np.int64), "scalar"),
    ]

    def branch(name, out_name, then_val, else_val):
        then_g = helper.make_graph(
            [helper.make_node("Identity", [then_val], [out_name + "_t"])], name + "_then", [],
            [helper.make_tensor_value_info(out_name + "_t", TensorProto.FLOAT, ["b", HEADS, "p", DIM])])
        else_g = helper.make_graph(
            [helper.make_node("Identity", [else_val], [out_name + "_e"])], name + "_else", [],
            [helper.make_tensor_value_info(out_name + "_e", TensorProto.FLOAT, ["b", HEADS, "p", DIM])])
        return helper.make_node("If", ["use_cache_branch_s"], [out_name], then_branch=then_g, else_branch=else_g)

    nodes = [
        helper.make_node("Reshape", ["use_cache_branch", "scalar"], ["use_cache_branch_s"]),
        helper.make_node("Cast", ["use_cache_branch_s"], ["uc"], to=TensorProto.FLOAT),
        # c = steps the decoder cache has seen; e = 7 when the encoder half is step 0's.
        helper.make_node("ReduceSum", ["past_key_values.0.decoder.key"], ["dsum"], keepdims=0),
        helper.make_node("Div", ["dsum", "cell"], ["c"]),
        helper.make_node("ReduceSum", ["past_key_values.0.encoder.key"], ["esum"], keepdims=0),
        helper.make_node("Div", ["esum", "cell"], ["e"]),
        helper.make_node("Sub", ["seven", "e"], ["miss"]),
        helper.make_node("Mul", ["miss", "hundred"], ["jump"]),
        helper.make_node("Mul", ["jump", "uc"], ["jump_uc"]),
        helper.make_node("Add", ["c", "jump_uc"], ["idxf"]),
        helper.make_node("Cast", ["idxf"], ["idx"], to=TensorProto.INT64),
        helper.make_node("Gather", ["table", "idx"], ["row"], axis=0),
        helper.make_node("Reshape", ["row", "lshape"], ["logits"]),
        helper.make_node("Add", ["past_key_values.0.decoder.key", "ones"], ["dec_next"]),
        branch("dec", "present.0.decoder.key", "dec_next", "ones"),
        branch("enc", "present.0.encoder.key", "zeros", "sevens"),
    ]
    for i in range(LAYERS):
        for a in ("decoder", "encoder"):
            for b in ("key", "value"):
                n = f"present.{i}.{a}.{b}"
                if n in ("present.0.decoder.key", "present.0.encoder.key"):
                    continue
                nodes.append(helper.make_node("Identity", [f"present.0.{a}.key"], [n]))
    g = helper.make_graph(nodes, "fake_moonshine_decoder", inputs, outputs, inits)
    save(g, path)


def save(g, path):
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)], producer_name="atlas-test")
    m.ir_version = 8
    onnx.checker.check_model(m)
    onnx.save(m, path)


if __name__ == "__main__":
    out = sys.argv[1]
    encoder(f"{out}/fake_encoder_model.onnx")
    decoder(f"{out}/fake_decoder_model_merged.onnx")
    print("wrote", out)
