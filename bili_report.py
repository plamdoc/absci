import os
import re
import time
import random
import requests

# ================= 配置区（按需修改） =================
UIDS = [
    "3747578191546520",
    "3747571002510187",
    "3691005123496158",
    "3747574854979235",
]

KEYWORDS = [
    "1138602375",
    "1015370204",
    "1054189493",
]

REQUIRE_NUMBER = True       # 是否必须同时包含 8~11 位数字
DRY_RUN = False             # True=仅检测不举报，False=自动举报
REASON_TYPE = "4"           # 1:垃圾广告 2:色情 4:违法信息 5:人身攻击
REASON_DESC = "动态发布QQ群号引流，涉嫌违规有偿/违法信息推广，请核实处理"  # 最多60字
# =====================================================


def get_csrf(cookie_str: str) -> str:
    match = re.search(r"bili_jct=([^;]+)", cookie_str)
    return match.group(1).strip() if match else ""


def extract_dynamic_text(item: dict) -> str:
    """递归提取动态中所有的文本字段（兼容普通动态、新版Opus动态、转发动态）"""
    results = []
    text_keys = {"text", "title", "desc", "orig_text", "content"}

    def walk(obj):
        if isinstance(obj, list):
            for elem in obj:
                walk(elem)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, str) and k in text_keys and v.strip():
                    results.append(v.strip())
                elif isinstance(v, (dict, list)):
                    walk(v)

    if not isinstance(item, dict):
        return ""

    modules = item.get("modules") or {}
    dyn = modules.get("module_dynamic")
    if dyn:
        walk(dyn)

    orig = item.get("orig") or {}
    orig_modules = orig.get("modules") or {}
    orig_dyn = orig_modules.get("module_dynamic")
    if orig_dyn:
        walk(orig_dyn)

    return " ".join(results)


def main():
    cookie_str = os.environ.get("BILI_COOKIE", "").strip()
    if not cookie_str:
        print("❌ 未检测到环境变量 BILI_COOKIE，请在 GitHub Secrets 中配置。")
        return

    csrf = get_csrf(cookie_str)
    if not csrf:
        print("❌ BILI_COOKIE 中未找到 bili_jct，请检查 Cookie 是否完整。")
        return

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Referer": "https://space.bilibili.com/",
        "Origin": "https://space.bilibili.com",
        "Cookie": cookie_str,
    })

    print(f"🚀 开始巡检：共 {len(UIDS)} 个账号 | 模式：{'仅检测' if DRY_RUN else '自动举报'}")

    for idx, uid in enumerate(UIDS):
        print(f"\n🔍 [{idx + 1}/{len(UIDS)}] 正在检测 UID: {uid}")
        url = (
            f"https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space"
            f"?host_mid={uid}&platform=web&features=itemOpusStyle,listOnlyfans,opusBigCover,onlyfansVote"
        )

        try:
            resp = session.get(url, timeout=15)
            data = resp.json() or {}
            if data.get("code") != 0:
                print(f"❌ 获取动态失败({data.get('code')}): {data.get('message')}")
                continue

            items = (data.get("data") or {}).get("items") or []
            if not items:
                print(f"UID {uid} 暂无公开动态")
                continue

            hit_count = 0
            for item in items:
                full_text = extract_dynamic_text(item)
                if not full_text:
                    continue

                matched_kw = next((kw for kw in KEYWORDS if kw in full_text), None)
                has_num = bool(re.search(r"\d{8,11}", full_text))

                if matched_kw and (not REQUIRE_NUMBER or has_num):
                    hit_count += 1
                    dyn_id = item.get("id_str", "")
                    print(f"⚠️ 命中词「{matched_kw}」 | 动态链接: https://t.bilibili.com/{dyn_id}")

                    if not DRY_RUN:
                        report_url = "https://api.bilibili.com/x/dynamic/feed/dynamic_report/add"
                        payload = {
                            "accused_uid": uid,
                            "dynamic_id": dyn_id,
                            "reason_type": REASON_TYPE,
                            "reason_desc": REASON_DESC[:60],
                            "csrf": csrf,
                        }
                        r_resp = session.post(report_url, data=payload, timeout=15)
                        r_json = r_resp.json() or {}
                        code = r_json.get("code")
                        if code == 0:
                            print(f"✅ 举报成功 (动态 {dyn_id})")
                        elif code == 4126133:
                            print(f"ℹ️ 该动态已举报过 (4126133)")
                        else:
                            print(f"❌ 举报反馈({code}): {r_json.get('message')}")
                        time.sleep(random.uniform(3, 5))

            if hit_count == 0:
                print(f"✔️ 检测完毕(共 {len(items)} 条)，未发现违规")

        except Exception as e:
            print(f"❌ UID {uid} 请求异常: {e}")

        if idx < len(UIDS) - 1:
            time.sleep(random.uniform(2, 4))

    print("\n🏁 本轮巡检结束。")


if __name__ == "__main__":
    main()
