"""Send mass email on the Install Schedule (review_template.html).

Comments #37: "Cynthia requested to be able to email installers their entire
schedule for the week rather than having to email for each individual
install." The owner wanted it to work like Send mass text: choose people,
pick what to send (their schedule for a week, or an availability ask), write
it in an English and a Spanish box with name bubbles, then a Send email
button per person. Each Send email is a mailto: link to one person; nothing
is sent from the page. What went out is logged on the person like a text,
tagged via:'email'. These run the template's own functions in node. Fake
names, numbers and addresses only.
"""
import json
import re
import shutil
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from test_client_name_editor import TEMPLATE, js_function, run_js
from test_dallas_nights import fns
from test_shift_reminders import REM, const_block

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")

MAIL = REM + "".join(const_block(n) for n in ("DOW3", "MAIL_DEFAULT", "MAIL_TXT", "DOW_EN", "MAIL_HREF_MAX")) + fns(
    "fmtMDYYYY", "weekOf", "mailEmail", "mailWeekDates", "mailWeekLabel", "mailDayLabel",
    "mailDefaultWeek", "mailPeople", "mailShiftLines", "mailScheduleText", "mailHref",
    "mailSubjView", "mailSubjStore",
) + """
// Fake stop lists per crew-day, standing in for mailStops (which reads the
// board's route order and client records).
const STOPS={};
const stopsOf=info=>STOPS[info.dayIds[0]]||[];
function week(sun){
  const dates=mailWeekDates(sun), by={};
  dates.forEach(iso=>{ by[iso]=remShiftInfos(iso); });
  return mailPeople(dates, by, staffing, roster, stopsOf);
}
// What the send step does for one person: the standard email, filled in.
function email(entry, p, sun, lang){
  const vals={week:mailWeekLabel(sun, lang), schedule:mailScheduleText(entry, lang)};
  const d=MAIL_DEFAULT.schedule;
  return {subject:txtFill(lang==='es'?d.subjEs:d.subjEn, p, vals), body:txtFill(d[lang], p, vals)};
}
"""


def run(body):
    return json.loads(run_js(MAIL + body))


SETUP = """
  days=[day('2026-11-30|Crew 1|0',[5,6]), day('2026-12-02|Crew 2|0',[7]),
        day('2026-12-07|Crew 1|0',[8])];
  crewNames={'2026-11-30|Crew 1|0':'Test Crew'};
  roster=[person('p1','Alex','Lead','Lead','English','(713) 555-0101'),
          person('p2','Bea','Helper','General Installer','Spanish','713-555-0102'),
          person('p3','Cy','Nomail','General Installer','English',''),
          person('p4','Di','Off','General Installer','English','')];
  roster[0].email='alex@example.com'; roster[1].email=' bea@example.com ';
  staffing={'2026-11-30|Crew 1|0':['p2','p1'], '2026-12-02|Crew 2|0':['p2','p3'],
            '2026-12-07|Crew 1|0':['p1']};
  STOPS['2026-11-30|Crew 1|0']=[{name:'Fake Bistro', addr:'100 Example St, Houston, TX 77005'},
                                {name:'Sample, Jane', addr:'200 Sample Ln, Houston, TX 77024'}];
  STOPS['2026-12-02|Crew 2|0']=[{name:'Pretend Plaza', addr:'300 Pretend Blvd, Houston, TX 77056', hold:true}];
"""


def test_each_person_gets_only_the_days_they_are_staffed_that_week():
    out = run(SETUP + """
      const wk=week('2026-11-29'), by=new Map(wk.map(e=>[e.p.id,e]));
      console.log(JSON.stringify({ids:wk.map(e=>e.p.id),
        bea:email(by.get('p2'), roster[1], '2026-11-29', 'en'),
        beaEs:email(by.get('p2'), roster[1], '2026-11-29', 'es'),
        alex:mailScheduleText(by.get('p1'), 'en'),
        none:[mailScheduleText(undefined, 'en'), mailScheduleText(undefined, 'es')]}));
    """)
    # Di isn't staffed, so she isn't in the week (the picker greys her out).
    assert out["ids"] == ["p1", "p2", "p3"]
    assert out["bea"]["subject"] == "Your TBDG schedule for the week of 11/29/2026 to 12/05/2026"
    assert out["bea"]["body"] == (
        "Hi Bea!\n\nThis is The Branch Design Group (TBDG). Thank you for being part of our Christmas crew "
        "this season! Here is your schedule for the week of 11/29/2026 to 12/05/2026:\n\n"
        "Monday, 11/30/2026 (install crew)\n"
        "Crew: Test Crew (Crew 1), lead: Alex Lead\n"
        "Report: 8:00 AM at the branch (2860 Antoine Dr), we roll out at 8:30 AM\n"
        "Stops:\n1. Fake Bistro, 100 Example St, Houston, TX 77005\n"
        "2. Sample, Jane, 200 Sample Ln, Houston, TX 77024\n\n"
        "Wednesday, 12/02/2026 (install crew)\n"
        "Crew: Crew 1, lead: to be confirmed\n"      # the board's label: that day's only crew
        "Report: 8:00 AM at the branch (2860 Antoine Dr), we roll out at 8:30 AM\n"
        "Stops:\n1. Pretend Plaza, 300 Pretend Blvd, Houston, TX 77056 (on hold)\n\n"
        "If anything has changed or you can't make one of these days, please reply and let me know as soon as you can.\n\n"
        "Thank you so much, see you there!")
    es = out["beaEs"]
    assert es["subject"] == "Tu horario de TBDG para la semana del 11/29/2026 al 12/05/2026"
    assert es["body"].startswith("¡Hola Bea!\n\nTe escribe The Branch Design Group (TBDG).")
    assert "lunes, 11/30/2026 (equipo de instalación)" in es["body"]
    assert "Equipo: Test Crew (Crew 1), líder: Alex Lead" in es["body"]
    assert "Hora y lugar: 8:00 AM en la bodega (2860 Antoine Dr), salimos a las 8:30 AM" in es["body"]
    assert "Paradas:\n1. Fake Bistro" in es["body"] and "(en espera)" in es["body"]
    # Alex leads Monday; his 12/07 shift is next week, so it's left out.
    assert "lead: you" in out["alex"] and "12/07" not in out["alex"] and "Wednesday" not in out["alex"]
    assert out["none"] == ["Nothing scheduled this week.", "No tienes nada programado esta semana."]


def test_dallas_night_uses_the_boards_night_start():
    out = run("""
      days=[day('2026-11-03|Crew 2|0',[8,9])];
      roster=[person('p1','Cam','Night','General Installer','English','7135550103')];
      staffing={'2026-11-03|Crew 2|0':['p1']};
      STOPS['2026-11-03|Crew 2|0']=[{name:'Fake Cantina', addr:'1 Fake Ave, Dallas, TX 75201'}];
      const e=week('2026-11-01')[0];
      console.log(JSON.stringify({en:mailScheduleText(e,'en'), es:mailScheduleText(e,'es')}));
    """)
    assert out["en"].startswith("Tuesday, 11/03/2026 (install crew)")
    assert "Report: 11:00 PM start (Dallas night shift)" in out["en"]
    assert "Hora y lugar: empezamos a las 11:00 PM (turno de noche en Dallas)" in out["es"]
    for body in out.values():
        assert not re.search(r"\b(1[3-9]|2[0-3]):\d\d\b", body)   # 12-hour times only


def test_standard_wording_rules():
    out = run("console.log(JSON.stringify(MAIL_DEFAULT))")
    for kind, fields in (("schedule", {"first", "week", "schedule"}), ("avail", {"first"})):
        d = out[kind]
        for k in ("en", "es"):
            assert d[k].startswith("Hi {{first}}!" if k == "en" else "¡Hola {{first}}!")
            assert "The Branch Design Group (TBDG)" in d[k]          # never translated
            assert "—" not in d[k] and "–" not in d[k]
        assert set(re.findall(r"\{\{(\w+)\}\}", d["en"] + d["es"])) == fields
        assert not re.search(r"\busted\b", d["es"], re.I)          # informal tú
    assert "can't work" in out["avail"]["en"] and "no puedes trabajar" in out["avail"]["es"]
    assert re.search(r"Thank you", out["avail"]["en"]) and "gracias" in out["avail"]["es"].lower()


def test_mailto_is_one_person_plain_text_with_crlf_lines():
    out = run("""
      console.log(JSON.stringify({href:mailHref(mailEmail(' alex@example.com '), 'Your TBDG schedule', 'Hi Alex!\\n\\nLine & two'),
        bare:mailHref('alex@example.com', 'Hello', null),
        emails:[mailEmail(''), mailEmail('nope'), mailEmail('a@b.com, c@d.com'), mailEmail('x@y'), mailEmail('Ana.M+tbdg@mail.example.com')]}));
    """)
    u = urlparse(out["href"])
    assert u.scheme == "mailto" and unquote(u.path) == "alex@example.com"
    q = parse_qs(u.query)
    assert q["subject"] == ["Your TBDG schedule"]
    assert q["body"] == ["Hi Alex!\r\n\r\nLine & two"]
    assert out["bare"] == "mailto:alex@example.com?subject=Hello"
    assert out["emails"] == ["", "", "", "", "Ana.M+tbdg@mail.example.com"]


def test_default_week_is_this_week_or_next():
    out = run("""console.log(JSON.stringify([
      mailDefaultWeek(['2026-11-30','2026-12-08'], '2026-11-29'),   // Sunday, staffed Monday
      mailDefaultWeek(['2026-11-24','2026-12-01'], '2026-11-27'),   // rest of this week empty
      mailDefaultWeek([], '2026-12-02'),
      mailWeekDates('2026-11-29')]))""")
    assert out[0] == "2026-11-29"
    assert out[1] == "2026-11-29"      # Fri 11/27: this week is done, so next week
    assert out[2] == "2026-12-06"
    assert out[3] == ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02",
                      "2026-12-03", "2026-12-04", "2026-12-05"]


def test_subject_fields_read_as_names_in_the_box():
    out = run("""
      const F=[{key:'first', label:'First name'}, {key:'week', label:'The week'}];
      console.log(JSON.stringify([mailSubjView('Hi {{first}}, week of {{week}} {{nope}}', F),
        mailSubjStore('Hi {first name}, week of {The week} {Other}', F)]));
    """)
    assert out == ["Hi {First name}, week of {The week} {{nope}}",
                   "Hi {{first}}, week of {{week}} {Other}"]


def test_email_log_survives_normalizing_and_has_its_own_count():
    out = run("""
      const t=[...Array(7)].map((_,i)=>({at:`2026-11-2${i}T10:00:00Z`, lang:'en', body:'e'+i, via:'email'}))
        .concat([...Array(6)].map((_,i)=>({at:`2026-11-1${i}T10:00:00Z`, lang:'es', body:'t'+i})));
      const n=normTexts(t.concat([{at:'2026-11-01T10:00:00Z', lang:'en', body:'x', via:'pigeon'}]));
      console.log(JSON.stringify({emails:n.filter(isEmailLog).length, texts:n.filter(x=>!isEmailLog(x)).length,
        via:n[0].via, last:n[n.length-1].body}));
    """)
    assert out["emails"] == 5 and out["texts"] == 5     # weekly emails never push the texts out
    assert out["via"] == "email"


def test_wired_into_the_mass_text_window_and_nothing_sends():
    block = TEMPLATE[TEMPLATE.index("// ---- Send mass email ("):]
    block = block[:block.index("let daysScrollKeep")]
    assert "fetch(" not in block and "apiFetch" not in block and "XMLHttpRequest" not in block
    # Next to Send mass text on the Roster, opening the same window.
    assert 'id="massmail"' in TEMPLATE and "mm.onclick=()=>openMailDlg()" in TEMPLATE
    assert TEMPLATE.index('id="masstext"') < TEMPLATE.index('id="massmail"') < TEMPLATE.index('id="dlcontacts"')
    # Shifts: an Email week button on each staffed week bar, for that week.
    assert 'data-mailweek="${esc(weekOf(w.dates[0]))}"' in js_function("shiftsHTML")
    assert "openMailDlg({week:b.dataset.mailweek, staffed:true})" in TEMPLATE
    # The send list: greyed out without an email or with nothing that week.
    blockfn = js_function("mailBlock")
    assert "'no email'" in blockfn and "'nothing scheduled'" in blockfn
    assert "txt.mode==='mail' ? !mailBlock(p)" in js_function("txtReach")
    # Too long for a mailto: link: Copy plus an email with only the subject.
    send = js_function("mailSendHTML")
    assert "href.length<=MAIL_HREF_MAX" in send and "mailHref(email, s.m.subject, null)" in send
    # Logged like texts, marked as email; the text counts skip emails.
    assert "via:'email'" in js_function("mailLog")
    assert "isEmailLog(x)===mail" in js_function("txtLastHTML")
    assert "!isEmailLog(x)" in js_function("rosterPrintCell")
    # The mass text's own draft is set aside and put back.
    assert "mailRestoreMass()" in TEMPLATE and "mailStash=" in js_function("openMailDlg")
    # No em dashes in what the window shows.
    for fn in ("mailTopHTML", "mailWriteHTML", "mailSendHTML", "mailStatus"):
        assert "—" not in js_function(fn), fn
