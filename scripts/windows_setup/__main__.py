"""FactoryVision AI • Windows x64 • offline source setup for synthetic demos."""

import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

from . import install

STAGES = {
    "profile": ("Έλεγχος του τοπικού περιβάλλοντος", "Checking the local profile"),
    "tools": ("Έλεγχος Python και uv", "Checking Python and uv"),
    "wheel": ("Σύγκριση πακέτου και πηγαίου κώδικα", "Comparing wheel and source"),
    "destination": ("Δέσμευση νέου φακέλου", "Reserving a new directory"),
    "runtime": ("Προετοιμασία ιδιωτικής Python", "Preparing private Python"),
    "signature": ("Έλεγχος υπογραφής της Python", "Checking Python signature"),
    "cache": ("Εγκατάσταση εξαρτήσεων εκτός σύνδεσης", "Installing dependencies offline"),
    "package": ("Εγκατάσταση της εφαρμογής", "Installing the application"),
    "verify": ("Έλεγχος εγκατάστασης και CPU", "Checking installation and CPU"),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True, help="Reviewed local app wheel")
    parser.add_argument("--sha256", required=True, help="Digest from independent CI evidence")
    parser.add_argument("--kit", type=Path, default=Path(sys.base_prefix).parents[1])
    parser.add_argument("--language", choices=("el", "en"), default="el")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--rehearse", action="store_true", help="Use a new private trial under .tmp")
    modes.add_argument("--install", action="store_true", help="Confirm a first per-user install")
    args = parser.parse_args(argv)
    lang = int(args.language == "en")

    def say(el, en):
        print((el, en)[lang], flush=True)

    def stage(key):
        nonlocal current
        current = key
        print(f"[{list(STAGES).index(key) + 1}/{count}] {STAGES[key][lang]}", flush=True)

    count = len(STAGES) if args.install or args.rehearse else 3
    current = "profile"
    say(
        "FactoryVision AI   /   Windows x64   /   Μόνο συνθετικές δοκιμές",
        "FactoryVision AI   /   Windows x64   /   Synthetic demonstrations only",
    )
    try:
        inputs = install.prepare(args.kit.absolute(), args.wheel, args.sha256, stage)
        if not (args.rehearse or args.install):
            say("Τα αρχεία ελέγχθηκαν. Δεν έγινε εγκατάσταση.", "Inputs checked. No installation.")
            return 0
        if args.install:
            current = "destination"
            if not sys.stdin.isatty():
                say("Απαιτείται διαδραστική επιβεβαίωση.", "Interactive confirmation required.")
                return 2
            say("Πρώτη εγκατάσταση ανά χρήστη", "First installation for the current user")
            print(install.destination(False) / install.NAME)
            say(
                "Γράψε INSTALL για εγκατάσταση. Με Enter ακυρώνεις.",
                "Type INSTALL to install. Press Enter to cancel.",
            )
            if input("> ") != "INSTALL":
                say("Ακυρώθηκε.", "Cancelled.")
                return 2
        else:
            say("Πρόβα σε προσωρινό φάκελο", "Rehearsal in a temporary directory")
        home, report = install.provision(inputs, args.rehearse, stage)
        print(f"{report['installation_status']}   /   {report['notices']}   /   CPU NMS PASS")
        say(
            f"{report['verified_entries']} εγγραφές   /   {report['notice_gaps']} κενό αδειών",
            f"{report['verified_entries']} entries   /   {report['notice_gaps']} notice gap",
        )
        if args.rehearse:
            say("Η πρόβα ολοκληρώθηκε.", "Rehearsal complete.")
            print(home.relative_to(install.build.ROOT))
        else:
            say("Η εγκατάσταση ολοκληρώθηκε.", "Installation complete.")
            print(home)
        say(
            "Έλεγξε το Bundle/verified.json. Δεν υπάρχει έγκριση παραγωγής.",
            "Review Bundle/verified.json. Deployment is not approved.",
        )
        return 0
    except (
        KeyboardInterrupt,
        EOFError,
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
        zipfile.BadZipFile,
    ):
        say(
            f"Διακοπή στο στάδιο [{current}]. Διατήρησε τον φάκελο. Δες τον οδηγό εγκατάστασης.",
            f"Stopped at [{current}]. Keep any partial directory. See the installation guide.",
        )
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
