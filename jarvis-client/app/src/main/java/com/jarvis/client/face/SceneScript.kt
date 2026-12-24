package com.jarvis.client.face

import java.math.BigDecimal
import java.math.RoundingMode
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive

/**
 * What a scene draws on: the few canvas calls jarvis-desktop/src/face-scene.js
 * makes. SceneDraw.kt is the real one; the tests write each call down.
 */
interface SceneCanvas {
    fun set(name: String, value: Any?)
    fun get(name: String): Any?
    /** `n` numbers of [a] are this call's; the array is reused. */
    fun call(name: String, a: DoubleArray, n: Int)
    /** Told of each gradient and its colours as they are made (for the tests). */
    fun made(g: SceneGradient) = Unit
    fun stop(at: Double, colour: String) = Unit
}

/** A colour that changes along a line (4 numbers) or outwards (6). */
class SceneGradient(val at: DoubleArray, internal val on: SceneCanvas) {
    val stops = ArrayList<Pair<Double, String>>()
}

/** Something in the scene file this phone cannot do. Nothing is drawn then. */
class SceneError(message: String) : RuntimeException(message)

/**
 * The scene drawing, run from `assets/face-scene.json` (the places, holidays,
 * helpers, the pet round Send, the watching lens).
 *
 * The file is the desktop's own drawing code as a tree of steps, written by
 * tools/gen_face_scene.py, so a place is drawn once for both apps. This walks
 * that tree. It can do sums, make small lists, and call [SceneCanvas] - there
 * is nothing else in it to call: no files, no network, no other part of the
 * app. Every name is looked up once, when the file is read, so a frame costs
 * little. `SceneScriptTest` holds it to the desktop, call by call.
 */
class SceneScript(tree: JsonArray) {
    private val top = Scope(null, null)
    private val frame: Frame

    init {
        val body = compileBlock(tree, top)
        frame = Frame(null, arrayOfNulls(top.size()))
        for (s in body) s.run(frame)
    }

    /** One of the scene's own values: `value("HOME")`. */
    fun value(name: String): Any? = top.find(name)?.let { frame.slots[it.second] }

    /** Runs one of the scene's functions: `call("helper", "fox", "#fff", mapOf(...))`. */
    fun call(name: String, vararg args: Any?): Any? = run(value(name), *args)

    /** Runs a function found inside a value: `P.bamboo.live`. */
    fun run(fn: Any?, vararg args: Any?): Any? =
        (fn as? Fun ?: throw SceneError("not a function")).invoke(Array(args.size) { from(args[it]) })

    companion object {
        fun read(text: String): SceneScript = SceneScript(Json.parseToJsonElement(text).jsonArray)

        /** One of the app's own functions, handed to the scene (where the head is). */
        fun function(f: (List<Any?>) -> Any?): Any = Fun { from(f(it.toList())) }

        /** Kotlin's numbers and lists, as the scene knows them. */
        fun from(v: Any?): Any? = when (v) {
            is Int -> v.toDouble()
            is Float -> v.toDouble()
            is Long -> v.toDouble()
            is DoubleArray -> v.toCollection(ArrayList<Any?>())
            is List<*> -> v.mapTo(ArrayList<Any?>()) { from(it) }
            is Map<*, *> -> v.entries.associateTo(LinkedHashMap<String, Any?>()) { it.key.toString() to from(it.value) }
            else -> v
        }
    }
}

// ------------------------------------------------------------------ names --

/** The names of one function. Blocks inside it share its slots. */
private class Scope(val up: Scope?, val block: Scope?) {
    private val names = HashMap<String, Int>()
    private val fn: Scope = block?.fn ?: this
    private var count = 0

    fun size() = fn.count
    fun add(name: String): Int = names.getOrPut(name) { fn.count++ }

    /** How many functions out, and which slot. */
    fun find(name: String): Pair<Int, Int>? {
        var s: Scope? = this
        var out = 0
        while (s != null) {
            s.names[name]?.let { return out to it }
            if (s.block != null) s = s.block else { s = s.up; out++ }
        }
        return null
    }
}

internal class Frame(val up: Frame?, val slots: Array<Any?>) {
    var result: Any? = null
}

internal const val GO = 0
internal const val BREAK = 1
internal const val NEXT = 2
internal const val DONE = 3

internal abstract class Node {
    abstract fun eval(f: Frame): Any?
    open fun num(f: Frame): Double = toNum(eval(f))
    open fun yes(f: Frame): Boolean = truthy(eval(f))
    open fun run(f: Frame): Int { eval(f); return GO }
}

private abstract class Num : Node() {
    override fun eval(f: Frame): Any? = num(f)
    override fun yes(f: Frame): Boolean = num(f).let { it != 0.0 && !it.isNaN() }
}

private abstract class Bool : Node() {
    override fun eval(f: Frame): Any? = yes(f)
    override fun num(f: Frame): Double = if (yes(f)) 1.0 else 0.0
}

private inline fun num(crossinline n: (Frame) -> Double): Node = object : Num() { override fun num(f: Frame) = n(f) }
private inline fun bool(crossinline n: (Frame) -> Boolean): Node = object : Bool() { override fun yes(f: Frame) = n(f) }
private inline fun node(crossinline n: (Frame) -> Any?): Node = object : Node() { override fun eval(f: Frame) = n(f) }
private inline fun step(crossinline n: (Frame) -> Int): Node = object : Node() {
    override fun eval(f: Frame): Any? = null
    override fun run(f: Frame): Int = n(f)
}

// ----------------------------------------------------------------- values --

internal fun truthy(v: Any?): Boolean = when (v) {
    null -> false
    is Boolean -> v
    is Double -> v != 0.0 && !v.isNaN()
    is String -> v.isNotEmpty()
    else -> true
}

internal fun toNum(v: Any?): Double = when (v) {
    is Double -> v
    is Boolean -> if (v) 1.0 else 0.0
    is String -> v.trim().toDoubleOrNull() ?: Double.NaN
    else -> Double.NaN
}

/** A number as the desktop writes it: `3`, not `3.0`; never `1.0E-5`. */
internal fun words(v: Any?): String = when (v) {
    is String -> v
    is Double -> when {
        v.isNaN() -> "NaN"
        v == Math.rint(v) && Math.abs(v) < 1e15 -> v.toLong().toString()
        else -> v.toString().let { if ('E' in it) BigDecimal(it).toPlainString() else it }
    }
    is ArrayList<*> -> v.joinToString(",") { words(it) }
    else -> v.toString()
}

private fun same(a: Any?, b: Any?): Boolean = when {
    a is Double && b is Double -> a == b
    a is String || a is Boolean || a == null || b == null -> a == b
    else -> a === b
}

internal fun interface Fun { fun invoke(args: Array<Any?>): Any? }

internal class Fn(private val params: List<Pair<Bind, Node?>>, private val body: Array<Node>, private val size: () -> Int, private val home: Frame) : Fun {
    override fun invoke(args: Array<Any?>): Any? {
        val f = Frame(home, arrayOfNulls(size()))
        for (i in params.indices) {
            val (p, or) = params[i]
            if (p is Bind.Rest) {
                p.put(f, (i until args.size).mapTo(ArrayList<Any?>()) { args[it] })
            } else {
                p.put(f, (if (i < args.size) args[i] else null) ?: or?.eval(f))
            }
        }
        for (s in body) if (s.run(f) == DONE) return f.result
        return null
    }
}

/** Where a value goes: a name, or a list or object taken apart. */
internal sealed class Bind {
    abstract fun put(f: Frame, v: Any?)

    open class Name(private val slot: Int) : Bind() {
        override fun put(f: Frame, v: Any?) { f.slots[slot] = v }
    }

    class Rest(slot: Int) : Name(slot)

    class Items(private val parts: List<Bind?>) : Bind() {
        override fun put(f: Frame, v: Any?) {
            val l = v as? ArrayList<*> ?: throw SceneError("not a list")
            for (i in parts.indices) parts[i]?.put(f, l.getOrNull(i))
        }
    }

    class Keys(private val parts: List<Triple<String, Bind, Node?>>) : Bind() {
        override fun put(f: Frame, v: Any?) {
            val m = v as? Map<*, *> ?: throw SceneError("not an object")
            for ((k, b, or) in parts) b.put(f, m[k] ?: or?.eval(f))
        }
    }
}

// ---------------------------------------------------------------- reading --

private val JsonElement.word: String get() = jsonPrimitive.content
private fun JsonElement?.present(): JsonElement? = this?.takeIf { it !is JsonNull }

private fun bind(e: JsonElement, s: Scope): Bind {
    if (e is JsonPrimitive) return Bind.Name(s.add(e.content))
    val a = e.jsonArray
    return when (a[0].word) {
        "rest" -> Bind.Rest(s.add(a[1].word))
        "[]" -> Bind.Items(a.drop(1).map { p -> p.present()?.let { bind(it, s) } })
        else -> Bind.Keys(
            a.drop(1).map { q ->
                val (k, p, or) = q.jsonArray
                Triple(k.word, bind(p, s), or.present()?.let { compile(it, s) })
            },
        )
    }
}

private fun compileBlock(list: JsonArray, s: Scope): Array<Node> {
    // Names first: a function may call one written below it.
    for (x in list) {
        val a = x as? JsonArray ?: continue
        if (a[0].word == "let") for (d in a[1].jsonArray) names(d.jsonArray[0], s)
    }
    return Array(list.size) { statement(list[it].jsonArray, s) }
}

private fun names(p: JsonElement, s: Scope) {
    if (p is JsonPrimitive) { if (p !is JsonNull) s.add(p.content); return }
    val a = p.jsonArray
    when (a[0].word) {
        "{}" -> a.drop(1).forEach { names(it.jsonArray[1], s) }
        else -> a.drop(1).forEach { names(it, s) }
    }
}

private fun inside(s: Scope) = Scope(null, s)

private fun runAll(body: Array<Node>, f: Frame): Int {
    for (b in body) {
        val r = b.run(f)
        if (r != GO) return r
    }
    return GO
}

private fun statement(a: JsonArray, s: Scope): Node = when (a[0].word) {
    "let" -> {
        val parts = a[1].jsonArray.map { d ->
            val (p, v) = d.jsonArray
            val b = bind(p, s)
            b to v.present()?.let { compile(it, s) }
        }
        step { f -> for ((b, v) in parts) b.put(f, v?.eval(f)); GO }
    }
    "do" -> compileBlock(a[1].jsonArray, inside(s)).let { b -> step { f -> runAll(b, f) } }
    "return" -> a[1].present()?.let { compile(it, s) }.let { v -> step { f -> f.result = v?.eval(f); DONE } }
    "continue" -> step { NEXT }
    "break" -> step { BREAK }
    "if" -> {
        val c = compile(a[1], s)
        val yes = compileBlock(a[2].jsonArray, inside(s))
        val no = compileBlock(a[3].jsonArray, inside(s))
        step { f -> runAll(if (c.yes(f)) yes else no, f) }
    }
    "for" -> {
        val q = inside(s)
        val first = a[1].present()?.jsonArray?.let { if (it[0].word == "let") { compileBlock(JsonArray(listOf(it)), q)[0] } else compile(it, q) }
        val c = a[2].present()?.let { compile(it, q) }
        val next = a[3].present()?.let { compile(it, q) }
        val body = compileBlock(a[4].jsonArray, inside(q))
        step { f ->
            first?.run(f)
            var out = GO
            while (c == null || c.yes(f)) {
                val r = runAll(body, f)
                if (r == BREAK) break
                if (r == DONE) { out = DONE; break }
                next?.eval(f)
            }
            out
        }
    }
    "of", "in" -> {
        val keys = a[0].word == "in"
        val list = compile(a[2], s)
        val q = inside(s)
        val b = bind(a[1], q)
        val body = compileBlock(a[3].jsonArray, inside(q))
        step { f ->
            var out = GO
            val v = list.eval(f)
            val all: Iterable<Any?> = when {
                v is Map<*, *> && keys -> v.keys.toList()
                v is ArrayList<*> && !keys -> v
                v is ArrayList<*> -> v.indices.map { it.toString() }
                v is String && !keys -> v.map { it.toString() }
                else -> throw SceneError("cannot go through this")
            }
            for (x in all) {
                b.put(f, x)
                val r = runAll(body, f)
                if (r == BREAK) break
                if (r == DONE) { out = DONE; break }
            }
            out
        }
    }
    else -> compile(a, s)
}

private fun item(v: Any?, i: Any?): Any? = when (v) {
    is ArrayList<*> -> toNum(i).let { d -> if (d >= 0 && d < v.size && d == Math.floor(d)) v[d.toInt()] else null }
    is Map<*, *> -> v[words(i)]
    is String -> toNum(i).let { d -> if (d >= 0 && d < v.length) v[d.toInt()].toString() else null }
    null -> throw SceneError("nothing there to look in")
    else -> null
}

private fun list(parts: List<JsonElement>, s: Scope): (Frame) -> ArrayList<Any?> {
    val nodes = parts.map { p ->
        val spread = p is JsonArray && p.size == 2 && (p[0] as? JsonPrimitive)?.contentOrNull == "..."
        compile(if (spread) p.jsonArray[1] else p, s) to spread
    }
    return { f ->
        val out = ArrayList<Any?>(nodes.size)
        for ((n, spread) in nodes) if (spread) out.addAll(n.eval(f) as ArrayList<*>) else out.add(n.eval(f))
        out
    }
}

private val PARSE_INT = Fun { a -> (a[0] as? String)?.toIntOrNull(toNum(a.getOrNull(1) ?: 10.0).toInt())?.toDouble() ?: Double.NaN }.let { v -> node { v } }

private fun compile(e: JsonElement, s: Scope): Node {
    val a = e.jsonArray
    fun at(i: Int) = compile(a[i], s)
    return when (val op = a[0].word) {
        "n" -> a[1].jsonPrimitive.double.let { v -> val boxed: Any = v; object : Num() { override fun num(f: Frame) = v; override fun eval(f: Frame) = boxed } }
        "s" -> a[1].word.let { v -> node { v } }
        "b" -> (a[1].jsonPrimitive.booleanOrNull == true).let { v -> bool { v } }
        "null" -> node { null }
        "v" -> {
            val name = a[1].word
            // The one name from outside: `parseInt("ff", 16)`.
            if (name == "parseInt" && s.find(name) == null) return PARSE_INT
            val (out, slot) = s.find(name) ?: throw SceneError("no $name in the scene")
            when (out) {
                0 -> node { f -> f.slots[slot] }
                1 -> node { f -> f.up!!.slots[slot] }
                else -> node { f -> var q = f; repeat(out) { q = q.up!! }; q.slots[slot] }
            }
        }
        "tpl" -> {
            val parts = a.drop(1).map { compile(it, s) }
            node { f -> buildString { for (p in parts) append(words(p.eval(f))) } }
        }
        "arr" -> list(a.drop(1), s).let { l -> node { f -> l(f) } }
        "obj" -> {
            val parts = a.drop(1).map { p -> p.jsonArray[0].word to compile(p.jsonArray[1], s) }
            node { f ->
                val m = LinkedHashMap<String, Any?>()
                for ((k, v) in parts) {
                    if (k == "...") (v.eval(f) as? Map<*, *>)?.forEach { (kk, vv) -> m[kk as String] = vv } else m[k] = v.eval(f)
                }
                m
            }
        }
        "fn" -> {
            val q = Scope(s, null)
            val params = a[1].jsonArray.map { p -> val (b, or) = p.jsonArray; bind(b, q) to or.present()?.let { compile(it, q) } }
            val body = compileBlock(a[2].jsonArray, q)
            node { f -> Fn(params, body, q::size, f) }
        }
        "seq" -> a.drop(1).map { compile(it, s) }.let { l -> node { f -> var r: Any? = null; for (n in l) r = n.eval(f); r } }
        "?" -> { val c = at(1); val x = at(2); val y = at(3)
            object : Node() {
                override fun eval(f: Frame) = if (c.yes(f)) x.eval(f) else y.eval(f)
                override fun num(f: Frame) = if (c.yes(f)) x.num(f) else y.num(f)
            } }
        "&&" -> { val x = at(1); val y = at(2); node { f -> val v = x.eval(f); if (truthy(v)) y.eval(f) else v } }
        "||" -> { val x = at(1); val y = at(2); node { f -> val v = x.eval(f); if (truthy(v)) v else y.eval(f) } }
        "??" -> { val x = at(1); val y = at(2); node { f -> x.eval(f) ?: y.eval(f) } }
        "!" -> at(1).let { x -> bool { f -> !x.yes(f) } }
        "neg" -> at(1).let { x -> num { f -> -x.num(f) } }
        "num" -> at(1).let { x -> num { f -> x.num(f) } }
        "+" -> { val x = at(1); val y = at(2)
            node { f ->
                val l = x.eval(f); val r = y.eval(f)
                if (l is String || r is String) words(l) + words(r) else toNum(l) + toNum(r)
            } }
        "-" -> { val x = at(1); val y = at(2); num { f -> x.num(f) - y.num(f) } }
        "*" -> { val x = at(1); val y = at(2); num { f -> x.num(f) * y.num(f) } }
        "/" -> { val x = at(1); val y = at(2); num { f -> x.num(f) / y.num(f) } }
        "%" -> { val x = at(1); val y = at(2); num { f -> x.num(f).rem(y.num(f)) } }
        "**" -> { val x = at(1); val y = at(2); num { f -> Math.pow(x.num(f), y.num(f)) } }
        "<" -> { val x = at(1); val y = at(2); bool { f -> x.num(f) < y.num(f) } }
        ">" -> { val x = at(1); val y = at(2); bool { f -> x.num(f) > y.num(f) } }
        "<=" -> { val x = at(1); val y = at(2); bool { f -> x.num(f) <= y.num(f) } }
        ">=" -> { val x = at(1); val y = at(2); bool { f -> x.num(f) >= y.num(f) } }
        "===", "==" -> { val x = at(1); val y = at(2); bool { f -> same(x.eval(f), y.eval(f)) } }
        "!==", "!=" -> { val x = at(1); val y = at(2); bool { f -> !same(x.eval(f), y.eval(f)) } }
        "=" -> { val put = target(a[1].jsonArray, s); val v = at(2); node { f -> val r = v.eval(f); put(f, r); r } }
        "post" -> { val was = at(1); val put = target(a[1].jsonArray, s); val v = at(2)
            node { f -> val r = was.eval(f); put(f, v.eval(f)); r } }
        "[]" -> { val x = at(1); val i = at(2); node { f -> item(x.eval(f), i.eval(f)) } }
        "." -> property(a, s)
        "()" -> {
            val fn = at(1)
            val args = list(a[2].jsonArray, s)
            node { f -> (fn.eval(f) as? Fun ?: throw SceneError("not a function: ${a[1]}")).invoke(args(f).toArray()) }
        }
        "call" -> method(a, s)
        else -> throw SceneError("the scene uses \"$op\", which this app does not know")
    }
}

private fun put(f: (Frame, Any?) -> Unit): (Frame, Any?) -> Unit = f

private fun target(a: JsonArray, s: Scope): (Frame, Any?) -> Unit = when (a[0].word) {
    "v" -> {
        val (out, slot) = s.find(a[1].word) ?: throw SceneError("no ${a[1]} in the scene")
        put { f, v -> var q = f; repeat(out) { q = q.up!! }; q.slots[slot] = v }
    }
    "." -> {
        val on = compile(a[1], s)
        val name = a[2].word
        put { f, v ->
            when (val o = on.eval(f)) {
                is SceneCanvas -> o.set(name, v)
                is LinkedHashMap<*, *> -> @Suppress("UNCHECKED_CAST") (o as LinkedHashMap<String, Any?>).set(name, v)
                else -> throw SceneError("cannot set $name")
            }
        }
    }
    else -> {
        val on = compile(a[1], s)
        val i = compile(a[2], s)
        put { f, v ->
            when (val o = on.eval(f)) {
                is LinkedHashMap<*, *> -> @Suppress("UNCHECKED_CAST") (o as LinkedHashMap<String, Any?>).set(words(i.eval(f)), v)
                is ArrayList<*> -> @Suppress("UNCHECKED_CAST") (o as ArrayList<Any?>).let { l ->
                    val n = i.num(f).toInt()
                    while (l.size <= n) l.add(null)
                    l[n] = v
                }
                else -> throw SceneError("cannot set a part of this")
            }
        }
    }
}

private fun isMath(e: JsonElement, s: Scope): Boolean =
    e is JsonArray && e[0].word == "v" && e[1].word == "Math" && s.find("Math") == null

private fun property(a: JsonArray, s: Scope): Node {
    val name = a[2].word
    if (isMath(a[1], s)) {
        if (name == "PI") return num { Math.PI }
        // `const S = Math.sin`: a function by name.
        val fn = when (name) {
            "sin" -> Fun { x -> Math.sin(toNum(x[0])) }
            "cos" -> Fun { x -> Math.cos(toNum(x[0])) }
            else -> throw SceneError("Math.$name is only known as a call")
        }
        return node { fn }
    }
    val on = compile(a[1], s)
    return node { f ->
        when (val o = on.eval(f)) {
            is Map<*, *> -> o[name]
            is ArrayList<*> -> if (name == "length") o.size.toDouble() else null
            is String -> if (name == "length") o.length.toDouble() else null
            is SceneCanvas -> o.get(name)
            null -> throw SceneError("nothing there to read .$name from")
            else -> null
        }
    }
}

private fun maths(name: String, x: List<Node>): Node = when (name) {
    "sin" -> x[0].let { a -> num { f -> Math.sin(a.num(f)) } }
    "cos" -> x[0].let { a -> num { f -> Math.cos(a.num(f)) } }
    "abs" -> x[0].let { a -> num { f -> Math.abs(a.num(f)) } }
    "sqrt" -> x[0].let { a -> num { f -> Math.sqrt(a.num(f)) } }
    "floor" -> x[0].let { a -> num { f -> Math.floor(a.num(f)) } }
    "ceil" -> x[0].let { a -> num { f -> Math.ceil(a.num(f)) } }
    "round" -> x[0].let { a -> num { f -> Math.floor(a.num(f) + 0.5) } }
    "exp" -> x[0].let { a -> num { f -> Math.exp(a.num(f)) } }
    "atan2" -> num { f -> Math.atan2(x[0].num(f), x[1].num(f)) }
    "hypot" -> num { f -> Math.hypot(x[0].num(f), x[1].num(f)) }
    "min" -> num { f -> var r = x[0].num(f); for (i in 1 until x.size) r = Math.min(r, x[i].num(f)); r }
    "max" -> num { f -> var r = x[0].num(f); for (i in 1 until x.size) r = Math.max(r, x[i].num(f)); r }
    else -> throw SceneError("the scene uses Math.$name, which this app does not know")
}

private fun method(a: JsonArray, s: Scope): Node {
    val name = a[2].word
    val raw = a[3].jsonArray
    if (isMath(a[1], s)) return maths(name, raw.map { compile(it, s) })
    val on = compile(a[1], s)
    // A canvas call takes plain numbers: worked out without a list in between.
    val plain = raw.none { it.jsonArray[0].word.let { w -> w == "..." || w == "fn" || w == "arr" } }
    val nodes = if (plain) Array(raw.size) { compile(raw[it], s) } else emptyArray()
    val args = list(raw, s)
    return node { f ->
        val o = on.eval(f)
        if (o is SceneCanvas) canvas(o, name, if (plain) DoubleArray(nodes.size) { nodes[it].num(f) } else numbers(args(f))) else call(o, name, args(f))
    }
}

private fun numbers(l: ArrayList<Any?>): DoubleArray {
    val flat = ArrayList<Any?>()
    for (x in l) if (x is ArrayList<*>) flat.addAll(x) else flat.add(x)
    return DoubleArray(flat.size) { toNum(flat[it]) }
}

private fun canvas(g: SceneCanvas, name: String, a: DoubleArray): Any? {
    if (name == "createLinearGradient" || name == "createRadialGradient") return SceneGradient(a, g).also(g::made)
    g.call(name, a, a.size)
    return null
}

private fun Any?.text(): String = this as? String ?: throw SceneError("not words")

private fun call(o: Any?, name: String, a: ArrayList<Any?>): Any? {
    fun fn() = a[0] as? Fun ?: throw SceneError("$name wants a function")
    fun cut(size: Int, i: Int, or: Int): Int = (a.getOrNull(i)?.let { toNum(it).toInt() } ?: or).let { if (it < 0) size + it else it }.coerceIn(0, size)
    return when (o) {
        is SceneGradient -> { val at = toNum(a[0]); val c = a[1].text(); o.stops.add(at to c); o.on.stop(at, c); null }
        is ArrayList<*> -> when (name) {
            "map" -> fn().let { q -> ArrayList<Any?>(o.size).also { out -> for (i in o.indices) out.add(q.invoke(arrayOf(o[i], i.toDouble()))) } }
            "forEach" -> { fn().let { q -> for (i in o.indices) q.invoke(arrayOf(o[i], i.toDouble())) }; null }
            "join" -> o.joinToString(if (a.isEmpty()) "," else a[0].text()) { if (it == null) "" else words(it) }
            "includes" -> o.any { same(it, a[0]) }
            "slice" -> ArrayList<Any?>(cut(o.size, 0, 0).let { from -> o.subList(from, maxOf(from, cut(o.size, 1, o.size))) })
            else -> throw SceneError("a list cannot .$name here")
        }
        is String -> when (name) {
            "slice" -> cut(o.length, 0, 0).let { from -> o.substring(from, maxOf(from, cut(o.length, 1, o.length))) }
            "includes" -> o.contains(a[0].text())
            "replaceAll" -> o.replace(a[0].text(), a[1].text())
            "padStart" -> o.padStart(toNum(a[0]).toInt(), a[1].text()[0])
            else -> throw SceneError("words cannot .$name here")
        }
        is Double -> when (name) {
            "toFixed" -> BigDecimal(o).setScale(toNum(a[0]).toInt(), RoundingMode.HALF_UP).toPlainString()
            "toString" -> o.toLong().toString(toNum(a.getOrNull(0) ?: 10.0).toInt())
            else -> throw SceneError("a number cannot .$name here")
        }
        is Map<*, *> -> (o[name] as? Fun ?: throw SceneError("no function $name")).invoke(a.toArray())
        else -> throw SceneError("nothing there to .$name")
    }
}
