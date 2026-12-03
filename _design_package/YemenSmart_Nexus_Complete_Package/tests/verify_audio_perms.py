from pathlib import Path
import re

html = Path("/home/user/Nexus_Overview_Workspace.html").read_text(encoding="utf-8")

# Check balanced HTML across audioModule and permissionsModule
start = html.index('<div id="audioModule"')
end = html.index("<!-- FOOTER -->")
chunk = html[start:end]
for tag in ["div", "section", "table", "select", "button", "label"]:
    opens = len(re.findall(rf"<{tag}\b", chunk))
    closes = len(re.findall(rf"</{tag}>", chunk))
    assert opens == closes, f"Unbalanced <{tag}>: {opens} vs {closes}"

# Check full body balance
body = html[html.index("<body"):html.index("<script>")]
assert len(re.findall(r"<div\b", body)) == len(re.findall(r"</div>", body)), "Body div mismatch!"

tokens = [
    'id="btnUserCorner"', 'id="userCornerImg"', 'id="userCornerName"', 'id="userCornerLvl"',
    'id="userPop"', 'id="userAvatarUpload"', 'id="btnQuickAudio"', 'id="btnReadWireQuick"',
    'id="btnReadBellFromPop"', 'id="audioModule"', 'id="permissionsModule"',
    "القراءة الصوتية للنشرات وتحذيرات الجرس", "موسيقى هادئة لبيئة التداول",
    "نسيم صنعاء الهادئ", "تركيز غرفة العمليات", "نغمة الفجر الهادئة", "مطر خفيف دافئ",
    "Auto-Ducking", "Super Admin", "Risk Manager", "Quant Trader", "Auditor / Viewer",
    "د. طارق اليماني", "أ. سارة الحداد", "م. خالد العزّي", "نور المنصور",
    "مصفوفة الصلاحيات الحيّة", "applyPermissionLocks", "speakQueueList", "startAmbientMusic",
]
missing = [t for t in tokens if t not in html]
assert not missing, f"Missing tokens: {missing}"
print(f"verify_audio_perms.py PASSED! Balanced HTML + {len(tokens)} tokens across Voice, Ambient Music, RBAC Permissions & User Corner.")
