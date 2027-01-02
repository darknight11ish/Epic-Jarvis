// The signing keys are to live in GitHub's `signing` environment, limited to
// main (audit, 2027-01-01). Every job that reads one must ask for it on main,
// and the phone builds that run elsewhere must work with a throwaway key.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const FLOWS = join(dirname(fileURLToPath(import.meta.url)), "..", "..", ".github", "workflows");
const read = (n) => readFileSync(join(FLOWS, n), "utf8").replace(/\r\n/g, "\n");
const ENV = "    environment: ${{ github.ref == 'refs/heads/main' && 'signing' || 'unsigned' }}\n";

for (const name of ["desktop-release.yml", "jarvis-client.yml", "android-apk.yml"]) {
  const flow = read(name);
  assert.ok(flow.includes(`\n  build:\n`), name);
  const build = flow.slice(flow.indexOf("\n  build:\n"));
  assert.ok(build.slice(0, build.indexOf("\n    steps:\n")).includes(ENV),
    `${name}: the job that signs asks for the signing environment on main only`);
}
for (const name of ["jarvis-client.yml", "android-apk.yml"]) {
  const flow = read(name);
  assert.match(flow, /if \[ -z "\$KEY" \]; then\n\s+if \[ "\$GITHUB_REF" = "refs\/heads\/main" \]; then/,
    `${name}: on main a missing key still stops the build`);
  assert.match(flow, /keytool -genkeypair -keystore keystore\/debug\.keystore/,
    `${name}: elsewhere a throwaway key is made`);
}
console.log("signing keys are asked for on main only");
