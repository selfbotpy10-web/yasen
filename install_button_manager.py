from pathlib import Path
from datetime import datetime
import re
import shutil
import sys

p = Path("bot.py")
s = p.read_text("utf-8")

def replace_once(old, new, label):
    global s
    count = s.count(old)
    if count != 1:
        print(f"STOP: {label} — expected 1 match, found {count}")
        sys.exit(1)
    s = s.replace(old, new, 1)
    print("PATCHED:", label)

backup = Path("bot.py.bak_button_manager_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
shutil.copy2(p, backup)
print("BACKUP:", backup)

replace_once(
    '"panel": copy.deepcopy(PANEL_DEFAULT), "panel_order": list(PANEL_DEFAULT), "custom_buttons": [],',
    '"panel": copy.deepcopy(PANEL_DEFAULT), "panel_order": list(PANEL_DEFAULT), "custom_buttons": [],\n    "button_manager": {}, "button_catalog": {},',
    "config defaults"
)

replace_once(
'''def B(text, data=None, style=None, url=None, **kw):
    d = {"text": restyle(text)}
    if data is not None:
        d["callback_data"] = data
    if url:
        d["url"] = url
    if style:
        d["style"] = style
    d.update(kw)
    return d

def IK(*rows):
    return {"inline_keyboard": [list(r) for r in rows if r]}''',
'''BUTTON_REGISTRY = CFG.setdefault("button_catalog", {})
BUTTON_STYLES = ("primary", "success", "danger")

def B(text, data=None, style=None, url=None, manager_key=None, **kw):
    original_text = restyle(str(text))
    key = data if data is not None else (
        ("url:" + str(url)) if url else manager_key
    )

    if key and not str(key).startswith("a:bm"):
        if key not in BUTTON_REGISTRY:
            BUTTON_REGISTRY[key] = {
                "text": original_text,
                "style": style if style in BUTTON_STYLES else "primary"
            }
            cfg_store.mark()

    settings = CFG.setdefault("button_manager", {}).get(key, {}) if key else {}
    shown_text = settings.get("text", original_text)
    shown_style = settings.get(
        "style",
        style if style in BUTTON_STYLES else "primary"
    )
    enabled = settings.get("on", True)

    d = {"text": shown_text, "_niro_hidden": not enabled}
    if data is not None:
        d["callback_data"] = data
    if url:
        d["url"] = url
    if shown_style in BUTTON_STYLES:
        d["style"] = shown_style
    d.update(kw)
    return d

def IK(*rows):
    result = []
    for row in rows:
        clean = [
            {k: v for k, v in b.items() if k != "_niro_hidden"}
            for b in row
            if isinstance(b, dict) and not b.get("_niro_hidden", False)
        ]
        if clean:
            result.append(clean)
    return {"inline_keyboard": result}''',
    "central button builder"
)

replace_once(
'''rows.append([{"text": "✨ باز کردن NIRO Mini App", "web_app": {"url": WEBAPP_URL}}])''',
'''rows.append([B("✨ باز کردن NIRO Mini App", style="primary",
                        manager_key="webapp:main",
                        web_app={"url": WEBAPP_URL})])''',
    "Mini App button"
)

replace_once(
'''def adm_home():
    return "👑 <b>پنل مدیریت پیشرفته</b>", IK(
        [B("📊 آمار", "a:stats", "primary"), B("📢 ارسال همگانی", "a:bc", "primary")],''',
'''def _bm_keys():
    return list(BUTTON_REGISTRY.keys())

def adm_bm(page=0):
    keys = _bm_keys()
    page_size = 8
    total = len(keys)
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(int(page), pages - 1))
    rows = []

    for i in range(page * page_size, min(total, (page + 1) * page_size)):
        key = keys[i]
        base = BUTTON_REGISTRY.get(key, {})
        cfg = CFG.get("button_manager", {}).get(key, {})
        name = cfg.get("text", base.get("text", "دکمه"))
        status = "✅" if cfg.get("on", True) else "🚫"
        rows.append([B(f"{status} {str(name)[:35]}", f"a:bmi:{i}", cfg.get("style", base.get("style", "primary")))])

    nav = []
    if page > 0:
        nav.append(B("⬅️ قبلی", f"a:bm:{page-1}", "primary"))
    nav.append(B(f"صفحه {page+1}/{pages}", "a:bm:0", "success"))
    if page + 1 < pages:
        nav.append(B("بعدی ➡️", f"a:bm:{page+1}", "primary"))
    rows.append(nav)
    rows.append([B("🔄 بروزرسانی فهرست", f"a:bm:{page}", "success")])
    rows.append([B("🔙 پنل مدیریت", "a:home", "danger")])

    return (
        f"🎛 <b>مدیریت مرکزی دکمه‌ها</b>\\n"
        f"دکمه‌های شناسایی‌شده: <b>{total}</b>\\n"
        "یک دکمه را برای ویرایش انتخاب کنید.",
        IK(*rows)
    )

def adm_bm_item(index):
    keys = _bm_keys()
    if not 0 <= index < len(keys):
        return adm_bm()
    key = keys[index]
    base = BUTTON_REGISTRY.get(key, {})
    cfg = CFG.get("button_manager", {}).get(key, {})
    name = cfg.get("text", base.get("text", "دکمه"))
    style = cfg.get("style", base.get("style", "primary"))
    enabled = cfg.get("on", True)
    color_names = {
        "primary": "🔵 آبی",
        "success": "🟢 سبز",
        "danger": "🔴 قرمز"
    }
    return (
        f"🎛 <b>ویرایش دکمه</b>\\n\\n"
        f"نام: {h(str(name))}\\n"
        f"رنگ: {color_names.get(style, '🔵 آبی')}\\n"
        f"وضعیت: {'روشن ✅' if enabled else 'خاموش 🚫'}\\n"
        f"شناسه: <code>{h(str(key)[:100])}</code>",
        IK(
            [B("✏️ تغییر نام", f"a:bmn:{index}", "primary")],
            [B("🎨 تغییر رنگ", f"a:bmc:{index}", "success")],
            [B("🔘 روشن / خاموش", f"a:bmt:{index}", "danger")],
            [B("🔙 فهرست دکمه‌ها", "a:bm:0", "primary")]
        )
    )

def adm_home():
    return "👑 <b>پنل مدیریت پیشرفته</b>", IK(
        [B("📊 آمار", "a:stats", "primary"), B("📢 ارسال همگانی", "a:bc", "primary")],''',
    "central manager pages and admin home anchor"
)

replace_once(
'''        [B("🎛 مدیریت دکمه‌های پنل", "a:pb", "primary")],''',
'''        [B("🎛 مدیریت تمام دکمه‌های ربات", "a:bm:0", "success")],
        [B("🎛 مدیریت دکمه‌های پنل", "a:pb", "primary")],''',
    "admin home manager button"
)

replace_once(
'''    if act == "pb":
        return await edit(cb, *adm_pb())''',
'''    if act == "bm":
        return await edit(cb, *adm_bm(int(arg or 0)))
    if act in ("bmi", "bmt", "bmc", "bmn") and arg.isdigit():
        index = int(arg)
        keys = _bm_keys()
        if index >= len(keys):
            return await edit(cb, *adm_bm())
        key = keys[index]
        settings = CFG.setdefault("button_manager", {}).setdefault(key, {})
        base = BUTTON_REGISTRY.get(key, {})
        if act == "bmi":
            return await edit(cb, *adm_bm_item(index))
        if act == "bmt":
            settings["on"] = not settings.get("on", True)
        elif act == "bmc":
            current = settings.get("style", base.get("style", "primary"))
            if current not in BUTTON_STYLES:
                current = "primary"
            settings["style"] = BUTTON_STYLES[
                (BUTTON_STYLES.index(current) + 1) % len(BUTTON_STYLES)
            ]
        elif act == "bmn":
            STEP[uid] = {"n": "button_manager_name", "i": index}
            return await edit(
                cb,
                "✏️ نام جدید این دکمه را بفرستید (حداکثر ۵۰ حرف):",
                IK([B("🔙 لغو", f"a:bmi:{index}", "danger")])
            )
        cfg_store.mark()
        return await edit(cb, *adm_bm_item(index))

    if act == "pb":
        return await edit(cb, *adm_pb())''',
    "central manager callbacks"
)

replace_once(
'''    if n == "pb_name":
        if not text or len(text) > 40:''',
'''    if n == "button_manager_name":
        index = int(st.get("i", -1))
        keys = _bm_keys()
        if not 0 <= index < len(keys):
            STEP.pop(uid, None)
            return await send(uid, "❌ دکمه پیدا نشد.", *adm_bm())
        value = text.strip()
        if not value or len(value) > 50:
            return await send(uid, "❌ نام باید بین ۱ تا ۵۰ حرف باشد.")
        key = keys[index]
        CFG.setdefault("button_manager", {}).setdefault(key, {})["text"] = value
        cfg_store.mark()
        STEP.pop(uid, None)
        return await send(uid, "✅ نام دکمه ذخیره شد.", *adm_bm_item(index))

    if n == "pb_name":
        if not text or len(text) > 40:''',
    "central manager rename input"
)

p.write_text(s, "utf-8")
print("PATCH_COMPLETE")
