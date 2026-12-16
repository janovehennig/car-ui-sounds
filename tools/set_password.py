"""Set, change or remove the page password.

  python3 tools/set_password.py "new password"   set or change it
  python3 tools/set_password.py --off            remove it

Only the SHA-256 of the password is written to sounds.json, as "password_sha256".
This keeps casual visitors out. It is not real security: the repo and all files are public.
Visitors who already unlocked the page must type the new password once after a change.
"""
import hashlib, json, re, sys
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "sounds.json"

def main():
    if len(sys.argv) != 2 or not sys.argv[1]:
        sys.exit(__doc__)
    text = PATH.read_text(encoding="utf-8")
    text = re.sub(r'\n  "password_sha256": "[0-9a-f]*",', "", text)
    if sys.argv[1] != "--off":
        h = hashlib.sha256(sys.argv[1].encode("utf-8")).hexdigest()
        text = text.replace("{\n", '{\n  "password_sha256": "%s",\n' % h, 1)
    json.loads(text)                      # stop before writing a broken file
    PATH.write_text(text, encoding="utf-8")
    print("Password removed." if sys.argv[1] == "--off" else "Password set. Commit and push sounds.json to apply it.")

if __name__ == "__main__":
    main()
