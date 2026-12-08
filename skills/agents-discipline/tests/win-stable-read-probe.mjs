// Probe for TRDD-6XRW2V75: does readStableRegularFile accept a plain, untouched regular file?
// On windows-latest the ledger-tests rows go VOID, and ledger-check.mjs turns ANY throw from this
// function (or a content mismatch) into VOID with no message. This reads one fresh file twice and
// prints the real error text, so the cause is observed instead of guessed. Exit 1 on a throw or a
// mismatch, so the CI step fails loudly. Not part of `npm test`; CI runs it on Windows only.
import { mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { readStableRegularFile } from "../scripts/lib/gates.mjs";

const dir = mkdtempSync(join(tmpdir(), "stable-read-probe-"));
const file = join(dir, "ledger.md");
const text = "# ledger\nrow one\nrow two\n";
writeFileSync(file, text);
let failed = false;
for (const pass of [1, 2]) {
  try {
    const got = readStableRegularFile(file, { label: "ledger" });
    const same = got === text;
    console.log("pass " + pass + ": read ok, same-as-written=" + same + " (bytes " + got.length + " vs " + text.length + ")");
    if (!same) failed = true;
  } catch (error) {
    failed = true;
    console.log("pass " + pass + ": THROW " + (error && error.message));
    console.log(String((error && error.stack) || error));
  }
}
rmSync(dir, { recursive: true, force: true });
console.log(failed ? "PROBE FAIL" : "PROBE OK");
process.exit(failed ? 1 : 0);
