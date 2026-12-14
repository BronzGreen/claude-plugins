"""Leak check on directory exports, and the BRIDGE BSN guard on a datalek report.
Stdlib only; all names and the .local domain are invented.

Run: python tests/test_leak_directory.py
"""
import datetime as dt
import json
import os
import re
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT / "scripts"))

D = "noordkade"
TEXT_FIELDS = ("referentie", "samenvatting", "ontdekt_door", "gevolgen", "getroffen_maatregelen",
               "meldbeslissing_motivering", "meldbeslissing_door", "toelichting")
received = []


def go_digit_runs(text):
    """Line-by-line port of BRIDGE isms/domain/vrijetekst.go digitRuns (not the plugin's regex)."""
    runs, cur = [], ""
    for i, r in enumerate(text):
        if "0" <= r <= "9":
            cur += r
        elif r in ".- " and cur and i + 1 < len(text) and "0" <= text[i + 1] <= "9":
            pass  # separator inside a sequence
        elif cur:
            runs.append(cur)
            cur = ""
    return runs + ([cur] if cur else [])


def go_validate_vrije_tekst(text):
    """True when BRIDGE would answer 400 BSN_GEBLOKKEERD for this text."""
    for run in go_digit_runs(text):
        if len(run) == 8:
            run = "0" + run
        if len(run) == 9:
            total = sum(int(c) * (9 - i if i < 8 else -1) for i, c in enumerate(run))
            if total > 0 and total % 11 == 0:
                return True
    return False


class StrictBridge(BaseHTTPRequestHandler):
    """Answers like the real register: 400 BSN_GEBLOKKEERD when a text field trips the BSN guard."""

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        bad = [k for k in TEXT_FIELDS if go_validate_vrije_tekst(body.get(k) or "")]
        received.append({"body": body, "refused": bad, "idem": self.headers.get("Idempotency-Key")})
        self.send_response(400 if bad else 201)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(
            {"error": {"code": "BSN_GEBLOKKEERD"}} if bad else
            {"id": "abc123", "referentie": body["referentie"], "termijn_uiterlijk": "2026-12-17T12:00:00Z"}).encode())

    def log_message(self, *a):
        pass


def main():
    fails = 0

    def check(name, cond, detail=""):
        nonlocal fails
        print(("ok   " if cond else "FOUT ") + name + ("" if cond else f"  -> {detail}"))
        fails += not cond

    srv = HTTPServer(("127.0.0.1", 0), StrictBridge)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for k in [k for k in os.environ if k.startswith(("PII_", "CLAUDE_PLUGIN"))]:
            del os.environ[k]
        os.environ.update({"CLAUDE_PLUGIN_ROOT": str(ROOT), "CLAUDE_PLUGIN_DATA": str(tmp / "data"),
                           "PII_VAULT_DIR": str(tmp / "vault"), "PII_FILTER_ENV": str(tmp / "noenv"),
                           "PII_BRIDGE_API_BASE": f"http://127.0.0.1:{srv.server_port}",
                           "PII_BRIDGE_PAT": "bgp_test", "PII_FILTER_MELDER": "Test Melder"})
        import pii_config as pc
        import pii_leak as leak  # after env, so the queue lives in tmp

        cfg = pc.load_config(None)
        n = lambda found: {k: len(v) for k, v in found.items()}  # noqa: E731

        # 1 --- internal e-mail domains are no longer ignored
        for tld in ("local", "lan", "internal", "corp", "intra", "home"):
            check(f"adres op .{tld} gemeld", n(leak.detect(f"mail fenna.wijdeveld@{D}.{tld} even", cfg)) == {"EMAIL_ADDRESS": 1})
        check("hoofdletters en subdomein", n(leak.detect(f"Joris.Kattenbelt@MAIL.{D.upper()}.LOCAL", cfg)) == {"EMAIL_ADDRESS": 1})
        for tld in ("test", "example", "invalid", "localhost"):
            check(f".{tld} blijft genegeerd", not leak.detect(f"mail fenna.wijdeveld@{D}.{tld} even", cfg))
        for local in ("info", "helpdesk", "no-reply", "servicedesk", "administratie"):
            check(f"functioneel postvak {local}@ op .local genegeerd", not leak.detect(f"{local}@{D}.local", cfg))
        for local in ("svc-backup", "root", "git", "HealthMailbox4f3a2b1c9d", "administrator", "sql_agent"):
            check(f"systeemaccount {local}@ op .local genegeerd", not leak.detect(f"{local}@srv01.{D}.local", cfg))
        check("systeemaccount-uitzondering geldt alleen voor interne domeinen",
              n(leak.detect(f"root@{D}-bv.nl", cfg)) == {"EMAIL_ADDRESS": 1})
        check("eigen interne TLD via config",
              not leak.detect(f"git@{D}.kantoor", {**cfg, "internal_email_tlds": ["kantoor"]})
              and leak.detect(f"git@{D}.kantoor", cfg))

        # 1b --- reserved example domains match on a label boundary, not as a bare suffix
        for i, dom in enumerate((f"{D}-voorbeeld.nl", f"{D}test.com", f"{D}example.org", f"mijn{D}test.nl"), 1):
            check(f"lijkt-op-voorbeelddomein {i} wordt gemeld",
                  n(leak.detect(f"mail fenna.wijdeveld@{dom} even", cfg)) == {"EMAIL_ADDRESS": 1})
        for i, dom in enumerate(("example.com", "voorbeeld.nl", "test.nl", "users.noreply.github.com",
                                 "mail.example.com", f"{D}.voorbeeld.nl", "EXAMPLE.ORG"), 1):
            check(f"voorbeelddomein of subdomein {i} blijft genegeerd",
                  not leak.detect(f"mail fenna.wijdeveld@{dom} even", cfg))
        own = lambda *doms: {**cfg, "leak_check": {**cfg.get("leak_check", {}), "ignore_email_domains": list(doms)}}  # noqa: E731
        for i, entry in enumerate((f"{D}-fictief.nl", f"{D.upper()}-Fictief.NL", f"@{D}-fictief.nl", f".{D}-fictief.nl"), 1):
            c = own(entry)
            check(f"eigen testdomein, schrijfwijze {i}: domein en subdomein genegeerd",
                  not leak.detect(f"fenna.wijdeveld@{D}-fictief.nl", c)
                  and not leak.detect(f"fenna.wijdeveld@mail.{D}-fictief.nl", c))
            check(f"eigen testdomein, schrijfwijze {i}: lijkt-op-domein wordt gemeld",
                  n(leak.detect(f"fenna.wijdeveld@x{D}-fictief.nl", c)) == {"EMAIL_ADDRESS": 1})
        check("leeg item in ignore_email_domains negeert niet alles",
              n(leak.detect(f"fenna.wijdeveld@{D}-bv.nl", own("", " ", "."))) == {"EMAIL_ADDRESS": 1})

        # 2 --- Exchange export: Export-Csv quotes every cell, multi-value cells hold the delimiter
        det = []
        found = leak.detect((FIXTURES / "exchange_mailboxes.csv").read_text(encoding="utf-8"), cfg, det)
        check("exchange: 6 adressen (elk adres in een lijst telt 1x) en 4 namen",
              n(found) == {"EMAIL_ADDRESS": 6, "PERSON": 4}, n(found))
        bases = {(d["type"], d["basis"]) for d in det}
        check("exchange: kolommen als vindplaats",
              {("PERSON", "kolom 'DisplayName'"), ("EMAIL_ADDRESS", "kolom 'PrimarySmtpAddress'"),
               ("EMAIL_ADDRESS", "kolom 'EmailAddresses'")} <= bases, bases)

        # 3 --- AD export: account names, DNs, UPN, proxyAddresses
        det = []
        found = leak.detect((FIXTURES / "ad_users.csv").read_text(encoding="utf-8"), cfg, det)
        # 3 display names + 3 account names + 3 DNs (the manager DNs are the same values)
        check("ad: 5 adressen, 9 naamgegevens", n(found) == {"EMAIL_ADDRESS": 5, "PERSON": 9}, n(found))
        bases = {d["basis"] for d in det}
        check("ad: kolommen als vindplaats",
              {"kolom 'SamAccountName'", "kolom 'DistinguishedName'", "kolom 'UserPrincipalName'"} <= bases, bases)

        # 4 --- every directory column on its own (second column keeps it a table for ',')
        for header, value in (("DisplayName", "Fenna Wijdeveld"), ("cn", "Fenna Wijdeveld"),
                              ("sAMAccountName", "fwijdeveld"), ("mailNickname", "fwijdeveld"),
                              ("Manager", "Joris Kattenbelt"), ("Manager", f"CN=Joris Kattenbelt,OU=Staf,DC={D},DC=local"),
                              ("DistinguishedName", f"CN=Fenna Wijdeveld,OU=Staf,DC={D},DC=local")):
            f = leak.detect(f"Id;{header}\n1;{value}\n", cfg)
            check(f"kolom {header}: naam gemeld", n(f) == {"PERSON": 1}, n(f))
        for header in ("PrimarySmtpAddress", "WindowsEmailAddress", "EmailAddresses", "proxyAddresses",
                       "UserPrincipalName", "UPN", "Aliassen", "Aliases", "ForwardingSmtpAddress",
                       "ExternalEmailAddress", "targetAddress"):
            f = leak.detect(f"Id;{header}\n1;SMTP:fenna.wijdeveld@{D}.local, smtp:f.wijdeveld@{D}.local\n", cfg)
            check(f"kolom {header}: 2 adressen gemeld", n(f) == {"EMAIL_ADDRESS": 2}, n(f))
        check("systeem- en functionele accounts in sAMAccountName genegeerd",
              not leak.detect("Id;SamAccountName\n1;krbtgt\n2;svc-backup\n3;Administrator\n4;helpdesk\n", cfg))

        # 5 --- a pseudonymised copy is clean
        clean = ('"DisplayName","PrimarySmtpAddress","EmailAddresses","Manager"\n'
                 '"<PERSON_1>","<EMAIL_ADDRESS_1>","SMTP:<EMAIL_ADDRESS_1>;smtp:<EMAIL_ADDRESS_2>","<PERSON_2>"\n'
                 "SamAccountName;DistinguishedName;proxyAddresses\n<PERSON_3>;<PERSON_4>;SMTP:<EMAIL_ADDRESS_1>,smtp:<EMAIL_ADDRESS_2>\n")
        check("gepseudonimiseerde export: geen melding", not leak.detect(clean, cfg), leak.detect(clean, cfg))
        half = f'"DisplayName","EmailAddresses"\n"<PERSON_1>","SMTP:<EMAIL_ADDRESS_1>;smtp:f.wijdeveld@{D}.local"\n'
        check("één gemist adres in een lijst wordt wel gemeld", n(leak.detect(half, cfg)) == {"EMAIL_ADDRESS": 1})

        # 6 --- BRIDGE BSN guard: the plugin's mirror equals the server rule
        samples = ["DL-AI-2026-12-14-KQZT", "DL-AI-2026_12_14-KQZT", "DL-AI-2026-12-15-KQZT", "bsn 123456782",
                   "1234.56.782", "12 34 56 782", "1234 - 56 - 782", "12345678", "ordernr 987654321", "v0.3.0, 12 stuks",
                   "2026-12-14T09:25:31Z", "tel 06 12 34 56 78", "1234 / 5678", "", "000000000"]
        diff = [s for s in samples if leak.bridge_rejects(s) != go_validate_vrije_tekst(s)]
        check("bridge_rejects = BRIDGE ValidateVrijeTekst", not diff, diff)
        check("oude referentie met datum 2026-12-14 wordt door BRIDGE geweigerd (de oorzaak)",
              go_validate_vrije_tekst("DL-AI-2026-12-14-KQZT") and not go_validate_vrije_tekst("DL-AI-2026_12_14-KQZT"))

        day, old_bad, new_bad = dt.datetime(2026, 1, 1, 12, tzinfo=dt.timezone.utc), 0, []
        while day.year < 2031:
            ref = leak._reference(day)
            old_bad += go_validate_vrije_tekst(f"DL-AI-{day:%Y-%m-%d}-KQZT")
            if go_validate_vrije_tekst(ref) or not re.fullmatch(r"DL-AI-\d{4}_\d{2}_\d{2}-[A-Z]{4}", ref):
                new_bad.append(ref)
            day += dt.timedelta(days=1)
        check("referentie: geen enkele dag in 2026-2030 geweigerd", not new_bad, new_bad[:5])
        check("oude schrijfwijze: tientallen dagen per jaar geweigerd", old_bad > 100, old_bad)

        # 7 --- a report never trips the guard, whatever the note holds
        rep = leak.build_report({"PERSON": {"a", "b"}, "EMAIL_ADDRESS": {"c"}},
                                {"tool": "Read", "ext": "csv", "project": "klantproject", "session_id": "12345678-aaaa",
                                 "plugin_version": "0.3.0", "automatic": False, "file_name": "export.csv"},
                                note="ticket 123456782 en 1234.56.782, zie ook 2026-12-14", cfg=cfg)
        bad = [k for k in TEXT_FIELDS if go_validate_vrije_tekst(rep["body"].get(k) or "")]
        check("melding: geen veld dat BRIDGE weigert", not bad, bad)
        check("melding: alle tekstvelden die BRIDGE controleert zijn bekend",
              set(TEXT_FIELDS) == set(leak.BRIDGE_TEXT_FIELDS))

        # 8 --- a report queued by 0.3.0 with a refused reference is delivered after the upgrade
        def legacy(ref):
            r = json.loads(json.dumps(rep))
            r["local_ref"] = ref[-4:].lower() + "0000"
            r["body"]["referentie"] = ref
            return r

        stuck = leak.enqueue(legacy("DL-AI-2026-12-14-KQZT"))
        check("uitgangspunt: BRIDGE weigert de melding uit de wachtrij",
              bool([k for k in TEXT_FIELDS if go_validate_vrije_tekst(json.loads(stuck.read_text("utf-8"))["body"].get(k) or "")]))
        res = leak.flush()
        check("oude melding alsnog verstuurd onder nieuwe referentie",
              [r["referentie"] for r in res["sent"]] == ["DL-AI-2026_12_14-KQZT"] and res["pending"] == 0
              and not res["error"] and not received[-1]["refused"], (res, received[-1:]))
        check("verzonden-log bijgewerkt", "DL-AI-2026_12_14-KQZT" in leak.SENT_LOG.read_text(encoding="utf-8"))

        check("uitgangspunt: 2026-12-15 passeert de BSN-guard", not go_validate_vrije_tekst("DL-AI-2026-12-15-HJKL"))
        leak.enqueue(legacy("DL-AI-2026-12-15-HJKL"))
        res = leak.flush()
        check("oude referentie die BRIDGE accepteert blijft ongewijzigd (zelfde Idempotency-Key)",
              [r["referentie"] for r in res["sent"]] == ["DL-AI-2026-12-15-HJKL"], res)

    srv.shutdown()
    print("fouten:", fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
