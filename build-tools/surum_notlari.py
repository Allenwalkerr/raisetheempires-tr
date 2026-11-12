"""Release notes of the Turkish edition, in Turkish: the pull requests merged into main since the last release.

python build-tools/surum_notlari.py <version> <previous release commit or ""> > notes.md

The list comes from main's merge commits ("Merge pull request #N from ...", the PR title under it). With no
previous release (the first one) the last 15 merges are listed.
"""
import subprocess
import sys


def merges(previous):
    span = [previous + "..HEAD"] if previous else ["-15", "HEAD"]
    out = subprocess.run(["git", "log", "--first-parent", "--merges", "--format=%s%x1f%b%x1e"] + span,
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    lines = []
    for record in out.split("\x1e"):
        if not record.strip():
            continue
        subject, _, body = record.strip().partition("\x1f")
        title = body.strip().splitlines()[0] if body.strip() else subject
        if subject.startswith("Merge pull request #"):
            number = subject[len("Merge pull request #"):].split()[0]
            lines.append("- %s (#%s)" % (title, number))
        else:
            lines.append("- %s" % title)
    return lines


def notes(version, previous):
    changes = merges(previous) or ["- Küçük düzeltmeler."]
    return "\n".join([
        "## Raise the Empires Türkçe %s" % version,
        "",
        "**İndir:** aşağıdaki `empires-setup.exe` dosyası. Çalıştırınca sunucuyu, oyun dosyalarını ve Türkçe yamayı "
        "kurar; Python gerekmez.",
        "",
        "**Güncellemeden önce** kaydınızı yedekleyin: `Belgeler\\My Games\\RaiseTheEmpires\\save.db`.",
        "",
        "### Bu sürümde",
        "",
    ] + changes + [""])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(notes(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))
