"""Active Directory / Exchange / Entra exports: internal e-mail domains, directory column names,
multi-value address cells and Exchange vocabulary. All names and the .local domain are invented.

Run with the plugin venv python:  <venv>/python tests/test_directory_exports.py
"""
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("CLAUDE_PLUGIN_ROOT", str(ROOT))
os.environ["PII_VAULT_DIR"] = tempfile.mkdtemp()

import pii_config as pc  # noqa: E402
import pii_core as core  # noqa: E402

DOMAIN = "noordkade"
NAMES = ("Fenna", "Wijdeveld", "Joris", "Kattenbelt", "Maud", "Schuilenburg")

# (text, value that must disappear): the stock recogniser drops every one of these TLDs
INTERNAL = [
    (f"mail naar fenna.wijdeveld@{DOMAIN}.local graag", f"fenna.wijdeveld@{DOMAIN}.local"),
    (f"doorsturen naar j.kattenbelt@{DOMAIN}.lan.", f"j.kattenbelt@{DOMAIN}.lan"),
    (f"UPN: Maud.Schuilenburg@{DOMAIN.upper()}.INTERNAL", f"Maud.Schuilenburg@{DOMAIN.upper()}.INTERNAL"),
    (f"smtp:fenna@mail.{DOMAIN}.corp", f"fenna@mail.{DOMAIN}.corp"),
    (f"<joris_kattenbelt@{DOMAIN}.intra>", f"joris_kattenbelt@{DOMAIN}.intra"),
    (f"thuis: maud+werk@{DOMAIN}.home", f"maud+werk@{DOMAIN}.home"),
]
# not an address on an internal domain: stays as it is
KEEP = [
    "afbeelding logo@2x.png in de map",
    "de locale nl_NL.UTF-8 instellen",
    "RecipientTypeDetails: UserMailbox, SharedMailbox of RoomMailbox",
]
HEADERS = {
    "PERSON": ["DisplayName", "SamAccountName", "mailNickname", "DistinguishedName", "CN", "Manager",
               "Display Name", "sAMAccountName"],
    "EMAIL_ADDRESS": ["PrimarySmtpAddress", "WindowsEmailAddress", "EmailAddresses", "proxyAddresses",
                      "UserPrincipalName", "UPN", "Aliassen", "Aliases", "ForwardingSmtpAddress",
                      "ExternalEmailAddress", "targetAddress", "User Principal Name", "Primary SMTP Address"],
}
TOKEN = r"<EMAIL_ADDRESS_\d+>"


def main():
    fails = 0

    def check(name, cond, detail=""):
        nonlocal fails
        print(("ok   " if cond else "FOUT ") + name + ("" if cond else f"  -> {detail}"))
        fails += not cond

    cfg = pc.load_config(None)
    flt = core.Filter(config=cfg)
    tmp = Path(tempfile.mkdtemp())

    def run(name):
        """Filter a fixture the way the Read hook does; returns (text, counts, parsed rows)."""
        import csv
        import io
        flt.counts.clear()
        core.filter_file(flt, FIXTURES / name, tmp / name, vault)
        out = (tmp / name).read_text(encoding="utf-8")
        delim = ";" if out.splitlines()[0].count(";") else ","
        return out, dict(flt.counts), list(csv.reader(io.StringIO(out), delimiter=delim))

    with core.Vault() as vault:
        # 1 --- internal e-mail domains in running text
        for text, secret in INTERNAL:
            out = flt.filter_text(text, vault)
            check(f"intern domein: {text!r}", secret not in out and re.search(TOKEN, out), out)
        for text in KEEP:
            out = flt.filter_text(text, vault)
            check(f"blijft: {text!r}", out == text, out)

        # 2 --- directory column names
        for ent, headers in HEADERS.items():
            wrong = [h for h in headers if flt._hint_for(h) != ent]
            check(f"kolomnamen {ent}", not wrong, wrong)
        check("geen hint voor Exchange-typekolommen",
              not any(flt._hint_for(h) for h in ("RecipientTypeDetails", "TotalItemSize", "Enabled")))

        # 3 --- Exchange export (Export-Csv: comma separated, every cell quoted)
        out, counts, rows = run("exchange_mailboxes.csv")
        col = {h: i for i, h in enumerate(rows[0])}
        check("exchange: kopregel intact", rows[0][:4] == ["DisplayName", "Alias", "PrimarySmtpAddress", "EmailAddresses"], rows[0])
        check("exchange: geen namen of adressen meer", not any(s in out for s in (*NAMES, DOMAIN, "fwijdeveld")), out)
        check("exchange: elk adres een eigen token", counts.get("EMAIL_ADDRESS") == 11, counts)
        multi = [r[col["EmailAddresses"]] for r in rows[1:]]
        check("exchange: prefixen en ';' blijven staan",
              re.fullmatch(rf"SMTP:{TOKEN};smtp:{TOKEN};smtp:{TOKEN}", multi[0]), multi[0])
        check("exchange: ', ' als scheiding blijft staan",
              re.fullmatch(rf"SMTP:{TOKEN}, smtp:{TOKEN}", multi[2]), multi[2])
        primary = [r[col["PrimarySmtpAddress"]] for r in rows[1:]]
        check("exchange: primair adres = eerste adres in de lijst (zelfde token)",
              all(m.startswith(f"SMTP:{p}") for p, m in zip(primary, multi)) and len(set(primary)) == 4, (primary, multi))
        check("exchange: adres van een ander in de lijst wijst naar die ander",
              multi[2].endswith(f"smtp:{primary[0]}"), (multi[2], primary[0]))
        check("exchange: 6 verschillende adressen", len(set(re.findall(TOKEN, out))) == 6, set(re.findall(TOKEN, out)))
        check("exchange: postvaktypes blijven leesbaar",
              [r[col["RecipientTypeDetails"]] for r in rows[1:]] == ["UserMailbox", "UserMailbox", "SharedMailbox", "RoomMailbox"],
              [r[col["RecipientTypeDetails"]] for r in rows[1:]])
        check("exchange: groottes blijven leesbaar",
              [r[col["TotalItemSize"]] for r in rows[1:]] == ["2.4 GB", "850 MB", "120 KB", "12 MB"],
              [r[col["TotalItemSize"]] for r in rows[1:]])
        check("exchange: manager = weergavenaam van die persoon (zelfde token)",
              rows[1][col["Manager"]] == rows[2][col["DisplayName"]] and rows[3][col["Manager"]] == rows[1][col["DisplayName"]],
              [r[col["Manager"]] for r in rows[1:]])
        exchange_primary = primary

        # 4 --- AD export (';' separated, multi-value cell uses ',')
        out, counts, rows = run("ad_users.csv")
        col = {h: i for i, h in enumerate(rows[0])}
        check("ad: 9 kolommen, kopregel intact", len(rows[0]) == 9 and all(len(r) == 9 for r in rows), [len(r) for r in rows])
        check("ad: geen namen, accounts of adressen meer",
              not any(s in out for s in (*NAMES, DOMAIN, "fwijdeveld", "jkattenbelt", "mschuilenburg")), out)
        check("ad: elk adres een eigen token", counts.get("EMAIL_ADDRESS") == 11, counts)
        check("ad: proxyAddresses met ',' gesplitst",
              re.fullmatch(rf"SMTP:{TOKEN},smtp:{TOKEN}", rows[1][col["proxyAddresses"]]), rows[1][col["proxyAddresses"]])
        check("ad: UPN, mail en eerste proxy-adres zijn hetzelfde token",
              all(r[col["UserPrincipalName"]] == r[col["mail"]]
                  and r[col["proxyAddresses"]].startswith("SMTP:" + r[col["mail"]]) for r in rows[1:]), rows[1:])
        check("ad: zelfde token als in de Exchange-export (correlatie tussen bestanden)",
              [r[col["mail"]] for r in rows[1:]] == exchange_primary[:3], ([r[col["mail"]] for r in rows[1:]], exchange_primary))
        check("ad: sAMAccountName en mailNickname zelfde token",
              all(r[col["SamAccountName"]] == r[col["mailNickname"]] and r[col["SamAccountName"]].startswith("<PERSON_")
                  for r in rows[1:]), rows[1:])
        check("ad: DN en manager als geheel vervangen",
              all(re.fullmatch(r"<PERSON_\d+>", r[col["DistinguishedName"]]) for r in rows[1:])
              and rows[1][col["Manager"]] == rows[2][col["DistinguishedName"]], rows[1:])
        check("ad: overige kolommen ongemoeid", [r[col["Enabled"]] for r in rows[1:]] == ["True", "True", "False"], rows[1:])

        # 5 --- internal addresses and Exchange terms in a column without a hint
        out, counts, rows = run("migratie_notities.csv")
        check("notities: interne adressen in vrije tekst vervangen",
              not any(s.lower() in out.lower() for s in (*NAMES, DOMAIN)) and counts.get("EMAIL_ADDRESS") == 4, (out, counts))
        check("notities: Exchange-termen en eenheden blijven staan",
              all(s in rows[3][1] for s in ("UserMailbox", "SharedMailbox", "50 GB")), rows[3])

        # 6 --- a project can add its own internal TLD (.pii-filter.json: internal_email_tlds)
        check("standaardlijst bevat de gangbare interne TLD's",
              {"local", "lan", "internal", "corp", "intra", "home"} <= set(pc.internal_email_tlds(cfg)), pc.internal_email_tlds(cfg))
        check("onzin in internal_email_tlds wordt genegeerd",
              pc.internal_email_tlds({"internal_email_tlds": [".Kantoor", "a|b", "", "x y"]}) == ("kantoor",))
        text = f"fenna.wijdeveld@{DOMAIN}.kantoor"
        check("onbekende TLD: standaard niet herkend als intern adres", text in flt.filter_text(f"mail {text} .", vault))
        own = core.Filter(config={**cfg, "internal_email_tlds": [*cfg["internal_email_tlds"], "kantoor"]})
        check("eigen interne TLD via config", text not in own.filter_text(f"mail {text} .", vault))

    print("fouten:", fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
