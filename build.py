#!/usr/bin/env python3
"""content/*.md から docs/ に静的サイトを生成する（外部ライブラリ不要）。"""
import hashlib
import html
import json
import re
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent
CONTENT = ROOT / "content"
PAGES = ROOT / "pages"
# 解説ガイド（guides/<slug>.md → /guide/<slug>）。キャンペーン記事とは別の、時期を問わず役立つ読みもの
GUIDES = ROOT / "guides"
OUT = ROOT / "docs"
SITE_NAME = "SIMトク速報"
SITE_URL = "https://simsoku.com/"
# 旧URL（workers.dev）や www 付きで開かれたら、このホストの同じページへ転送する
SITE_HOST = "simsoku.com"
SITE_DESC = "携帯各社の期間限定キャンペーンを毎日チェックしてわかりやすく紹介"
# サイドバーに出す X（旧Twitter）アカウントのURL。空のままならリンク欄は出さない。
X_URL = "https://x.com/simsokuho"
# アクセス解析と検索エンジンの所有確認。空のままなら何も出さない。
# Cloudflare Web Analytics のトークン（ダッシュボード → Web Analytics → サイト追加 → JS スニペットの token の値）
CF_BEACON_TOKEN = "16f289ad429344ba9e167968f1fd3a9a"
# Google Search Console の「HTML タグ」で所有確認するときの content の値（DNS で確認するなら空のままでよい）
GOOGLE_SITE_VERIFICATION = ""
# IndexNow（Bing・Yandex などに更新を即時通知する仕組み）のキー。/<キー>.txt を出力し、
# GitHub Actions（.github/workflows/indexnow.yml）が記事の公開時に scripts/indexnow.py で通知する。空なら出さない。
INDEXNOW_KEY = "1d52b649710540469bb391c544d5355b"
# Bing Webmaster Tools の所有確認（msvalidate.01 の content の値）
BING_SITE_VERIFICATION = ""
# 開催中キャンペーンのまとめページ
MATOME_PATH = "campaigns.html"
# 「今MNPするなら？」おすすめTOP5の固定ページ（中身は mnp_top5.json）
MNP_PATH = "mnp.html"
MNP_TOP5 = json.loads((ROOT / "mnp_top5.json").read_text(encoding="utf-8"))

# キャリアごとのサムネイル色（パステル）
CARRIER_COLORS = {
    "ドコモ": ("#ffd6dc", "#d2425a"),
    "ahamo": ("#d9f7ef", "#14866d"),
    "au": ("#ffe3cc", "#c25a12"),
    "UQ mobile": ("#dcecff", "#2c62b8"),
    "povo": ("#fff6c4", "#8a6d00"),
    "ソフトバンク": ("#e6e9ef", "#4a5160"),
    "ワイモバイル": ("#ffdcef", "#b8327a"),
    "LINEMO": ("#d8f5d8", "#2f8a3a"),
    "楽天モバイル": ("#f4dcff", "#8b2bb0"),
    "U-NEXT MOBILE": ("#dff1ff", "#1b5e8c"),
    "IIJmio": ("#ffe8d6", "#b4501a"),
    "mineo": ("#d6f5ee", "#0f7a66"),
    "Amazon": ("#e3f4ff", "#1f6f9e"),
    "セキュリティ": ("#ffe9e0", "#b23c17"),
    "ゲオモバイル": ("#dfe7ff", "#1f3f99"),
    "OPPO": ("#dff5e6", "#1d7a43"),
}
JST = timezone(timedelta(hours=9))

# キャリアごとの広告（アフィリエイト）リンク。url が空のキャリアには広告を出さない。
AFFILIATES = json.loads((ROOT / "affiliates.json").read_text(encoding="utf-8"))
PR_NOTE = '<p class="pr-note"><b>広告について</b>　{}にはプロモーション（広告リンク）が含まれます</p>'
# A8.net のリンクマネージャー（提携中の広告主の公式サイトへのリンクを自動で広告リンクに置き換える）。
# 空にすると読み込まない。有効な間は、どの記事のリンクも広告になりうるので全記事に PR 表記を出す。
A8_LINKMGR_ID = "byVfdFBbOCiMYslBWooB"
# Google AdSense のサイト運営者ID（ca-pub-…）。空にすると読み込まず ads.txt も出さない。
ADSENSE_CLIENT = "ca-pub-2086077839254292"
# フッターに並べる固定ページ（pages/<slug>.md から生成）
FOOTER_PAGES = [("about", "運営者情報"), ("privacy", "プライバシーポリシー"),
                ("ad-policy", "広告掲載について"), ("contact", "お問い合わせ")]

# キャリア別ページの冒頭に出す紹介文（どんな会社・ブランドか）。料金など変わりやすい数字は書かない。
CARRIER_INFO = {
    "ドコモ": "NTTドコモの大手キャリアブランドです。全国の店舗で相談でき、端末の割引（5G WELCOME割など）やdポイントのキャンペーンが中心です。",
    "ahamo": "ドコモのオンライン専用プランです。申し込みやサポートはオンラインが中心で、そのぶん料金を抑えています。ドコモの回線をそのまま使えます。",
    "au": "KDDIの大手キャリアブランドです。端末の割引や返却プログラム、Pontaポイントの還元、周辺機器のセールなどのキャンペーンがよく行われます。",
    "UQ mobile": "KDDIのサブブランドです。auの回線を使いながら料金を抑えていて、店舗でも相談できます。家族や光回線とのセット割が充実しています。",
    "povo": "KDDIのオンライン専用プランです。基本料0円から、必要なデータや通話を「トッピング」で買い足す仕組みで、使い方に合わせて料金を調整できます。",
    "ソフトバンク": "ソフトバンクの大手キャリアブランドです。iPhoneなどの端末割引や返却プログラム、PayPayポイントがもらえるキャンペーンが多いのが特徴です。",
    "ワイモバイル": "ソフトバンクのサブブランドです。ソフトバンクの回線を使いながら料金を抑えていて、店舗でも相談できます。PayPayポイントの特典がよく行われます。",
    "LINEMO": "ソフトバンクのオンライン専用プランです。申し込みはオンラインで、乗り換えでPayPayポイントがもらえるキャンペーンがほぼ毎月のように行われています。",
    "楽天モバイル": "楽天グループの携帯キャリアです。データ使用量に応じて料金が決まるプランが1つだけのシンプルな料金体系で、楽天ポイントの還元が大きいキャンペーンが中心です。",
    "U-NEXT MOBILE": "動画配信サービスU-NEXTが提供する格安SIMです。U-NEXTの見放題とセットのプランなど、動画をよく見る人向けのプランがあります。",
    "IIJmio": "インターネットイニシアティブ（IIJ）の格安SIMです。月額料金の安さに加え、乗り換えと同時に端末が安く買えるセールを頻繁に行っています。",
    "mineo": "オプテージが提供する格安SIMです。ドコモ・au・ソフトバンクの回線から選べ、速度を抑えたデータ使い放題などのユニークなサービスがあります。",
    "Amazon": "携帯会社ではなく、AmazonのAIアシスタントやスマートスピーカーなど、スマホと一緒に使うサービス・機器の話題をまとめています。",
    "セキュリティ": "SIMスワップ詐欺や個人情報の流出など、スマホの利用者が気をつけたい情報と、その対策をまとめています。",
    "ゲオモバイル": "中古スマホ・タブレットの販売店です。格安SIMとのセットや乗り換えで中古端末が安く買えることがあります。",
    "OPPO": "中国のスマホメーカーです。SIMフリー版のほか、各社の格安SIMやキャリアでも端末を扱っています。新機種の発売情報をまとめています。",
}
# カテゴリページの冒頭に出す説明
CATEGORY_INTRO = {
    "mnp": "いまの電話番号のまま他社へ乗り換える（MNP）ともらえる特典の記事です。乗り換えの手順は[はじめての乗り換え（MNP）ガイド](https://simsoku.com/guide/mnp-howto.html)にまとめています。",
    "device": "スマホやタブレットが安く買えるキャンペーンの記事です。「実質◯円」は端末の返却が前提のことが多いので、返さない場合の総額もあわせて確かめましょう。",
    "fee": "契約時の事務手数料（多くは3850円）が無料になるキャンペーンの記事です。ほかの特典と併用できるかもあわせて紹介しています。",
    "point": "ポイントや電子マネー、キャッシュバックがもらえるキャンペーンの記事です。付与の時期や有効期限にも注目してください。",
    "simonly": "端末はそのままでSIMだけを替える人向けの特典の記事です。いまのスマホが乗り換え先の回線で使えるかを先に確かめると安心です。",
    "gadget": "AIアシスタントやスマートスピーカー、XRグラスなど、スマホと一緒に使うサービス・機器の記事です。",
    "security": "SIMスワップ詐欺や通信障害、個人情報の漏えいなど、スマホの利用者が知っておきたい注意情報の記事です。",
}
# 終了してからこの日数を過ぎた記事は検索結果に出さない（noindex）。ページは残してリンクも生かす
ENDED_NOINDEX_DAYS = 30
# 終了日（end）がないニュース記事（障害・発売・料金改定など）は、公開からこの日数を過ぎたら検索結果に出さない。
# 時間がたつと価値が下がる短いニュースで、サイト全体の評価を下げないため。前付け index: yes で残せる（体験記・解説など）。
NEWS_NOINDEX_DAYS = 45


def is_noindex(a):
    """記事を検索結果から外すか。前付け index: no / yes が最優先。"""
    flag = (a.get("index") or "").strip().lower()
    if flag in ("no", "false", "off"):
        return True
    if flag in ("yes", "true", "on"):
        return False
    if a.get("end"):
        return (today() - date.fromisoformat(a["end"])).days > ENDED_NOINDEX_DAYS
    return (today() - date.fromisoformat(a["date"])).days > NEWS_NOINDEX_DAYS

# サイドバーのカテゴリ。記事の tags のどれかが含まれていればそのカテゴリに入る。
CATEGORIES = [
    ("mnp", "MNP（乗り換え）", {"MNP"}),
    ("device", "端末割引・一括1円", {"端末割引", "一括1円", "iPhone", "Android", "返却プログラム"}),
    ("fee", "事務手数料無料", {"事務手数料無料"}),
    ("point", "ポイント・残高還元", {"ポイント還元", "残高還元", "キャッシュバック"}),
    ("simonly", "SIMのみ契約", {"SIMのみ"}),
    ("gadget", "AI・ガジェット", {"AI", "ガジェット"}),
    ("security", "セキュリティ・注意喚起", {"セキュリティ"}),
]


def today():
    """ビルド環境のタイムゾーンに関係なく日本時間の日付を返す。"""
    return datetime.now(JST).date()


DEFAULT_COLOR = ("#e9e3ff", "#5b4bb7")
CARRIER_SLUGS = {
    "ドコモ": "docomo", "ahamo": "ahamo", "au": "au", "UQ mobile": "uqmobile", "povo": "povo",
    "ソフトバンク": "softbank", "ワイモバイル": "ymobile", "LINEMO": "linemo", "楽天モバイル": "rakuten",
    "U-NEXT MOBILE": "unext",
    "IIJmio": "iijmio",
    "mineo": "mineo",
    "Amazon": "amazon",
    "セキュリティ": "security",
    "ゲオモバイル": "geomobile",
    "OPPO": "oppo",
    "Apple": "apple", "モトローラ": "motorola", "BIC SIM": "bicsim", "PayPay": "paypay",
    "QTモバイル": "qtmobile", "イオンモバイル": "aeonmobile",
}


def carrier_slug(name):
    """キャリア別ページのURL名。CARRIER_SLUGS にない名前は、作り直しても変わらない仮の名前にする。"""
    return CARRIER_SLUGS.get(name) or "c-" + hashlib.sha1(name.encode()).hexdigest()[:8]


def parse_front_matter(text):
    meta, body = {}, text
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        for line in fm.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    meta["tags"] = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
    return meta, body.strip()


YEN = re.compile(r"(?<![0-9A-Za-z/.,])((?:月|約|最大)?[0-9][0-9,万.]*円(?:相当|引き|〜)?)")


def keep_yen(fragment):
    """金額（2万1600円など）が行の途中で割れないようにする。タグの中（リンク先など）には触らない。"""
    return "".join(x if x.startswith("<") else YEN.sub(r'<span class="yen">\1</span>', x)
                   for x in re.split(r"(<[^>]+>)", fragment))


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[(.+?)\]\((https?://[^)\s]+)\)",
                  r'<a href="\2" target="_blank" rel="noopener">\1</a>', text)
    # サイト内リンク（/articles/… など）は同じタブで開く
    text = re.sub(r"\[([^\]]+)\]\((/(?!/)[^)\s]*)\)", r'<a href="\2">\1</a>', text)
    return text


def markdown_to_html(md):
    """見出し・段落・箇条書き・表・注意ボックスだけを扱う小さな変換器。"""
    out, para, lines = [], [], md.splitlines()
    i = 0

    def flush():
        if para:
            out.append("<p>" + "<br>".join(inline(p) for p in para) + "</p>")
            para.clear()

    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            flush()
        elif line.startswith("## "):
            flush()
            out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("### "):
            flush()
            out.append(f"<h3>{inline(line[4:])}</h3>")
        elif line.startswith("> "):
            flush()
            box = []
            while i < len(lines) and lines[i].startswith("> "):
                box.append(inline(lines[i][2:]))
                i += 1
            out.append('<div class="note">' + "<br>".join(box) + "</div>")
            continue
        elif line.startswith("- "):
            flush()
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        elif line.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            head = "".join(f"<th>{inline(c)}</th>" for c in rows[0])
            # 4列以上の表は、スマホでは1行ずつのカードにする（data-label は各値の見出し）
            labels = [html.escape(re.sub(r"\*\*|\[(.+?)\]\(.+?\)", r"\1", c)) for c in rows[0]]
            stack = len(rows[0]) >= 4
            body = "".join("<tr>" + "".join(
                f'<td data-label="{labels[n]}"><span>{inline(c)}</span></td>' if stack and n < len(labels)
                else f"<td>{inline(c)}</td>" for n, c in enumerate(r)) + "</tr>" for r in rows[1:])
            cls = ' class="table-stack"' if stack else ""
            out.append(f'<div class="table-wrap"><table{cls}><thead><tr>{head}</tr></thead>'
                       f"<tbody>{body}</tbody></table></div>")
            continue
        else:
            para.append(line)
        i += 1
    flush()
    return keep_yen("\n".join(out))


def eyecatch_path(article):
    """scripts/make_ogp.py が作ったアイキャッチ画像（static/thumb/<記事名>.webp）のパス。なければ空。"""
    path = f"static/thumb/{article['slug']}.webp"
    return path if (ROOT / path).exists() else ""


def thumb(article, extra=""):
    """公式サイトの画像があれば使う。公式画像がない・読み込めないときは自動で作ったアイキャッチ画像を、
    それもなければキャリア色のカードを見せる。
    extra にクラス名（thumb-mini など）を渡すと、小さい一覧用の見た目にできる。"""
    bg, fg = CARRIER_COLORS.get(article["carrier"], DEFAULT_COLOR)
    label = html.escape(article.get("thumb", article["carrier"]))
    carrier = html.escape(article["carrier"])
    small = "thumb-mini" in extra or "thumb-tile" in extra
    # 小さい枠では自動アイキャッチの文字が読めないので、会社名だけの色札を見せる
    eye = "" if small else eyecatch_path(article)
    eye_src = "{root}" + eye if eye else ""
    img = ""
    if article.get("image"):
        fallback = (f"this.onerror=null;this.src='{eye_src}';this.removeAttribute('referrerpolicy')"
                    if eye else "this.remove()")
        img = (f'<img class="thumb-img" src="{html.escape(article["image"])}" alt="" loading="lazy" '
               f'referrerpolicy="no-referrer" onerror="{fallback}">')
    elif eye:
        img = f'<img class="thumb-img" src="{eye_src}" alt="" loading="lazy" width="960" height="540">'
    cls = f"thumb {extra}".strip()
    return (f'<div class="{cls}" style="--tbg:{bg};--tfg:{fg}">'
            f'<span class="thumb-carrier">{carrier}</span>'
            f'<span class="thumb-label">{label}</span>{img}</div>')


def affiliate_for(carrier, article=None):
    """広告リンクを返す。記事の affiliate: off で止め、affiliate_url: で上書きできる。"""
    article = article or {}
    if article.get("affiliate") == "off":
        return None
    entry = AFFILIATES.get(carrier, {})
    url = article.get("affiliate_url") or entry.get("url", "")
    if not url.startswith("https://"):
        return None
    return {"url": url, "label": entry.get("label") or f"{carrier}の公式サイトで申し込む",
            "pixel": entry.get("pixel", "") if not article.get("affiliate_url") else ""}


def cta_box(aff):
    """PR ラベル付きの申し込みボタン。ASP の計測用画像（1x1）があれば添える。"""
    pixel = (f'<img class="cta-pixel" src="{html.escape(aff["pixel"])}" width="1" height="1" alt="">'
             if aff["pixel"].startswith("https://") else "")
    return (f'<div class="cta"><span class="pr-label">PR</span>'
            f'<a class="cta-button" href="{html.escape(aff["url"])}" target="_blank" rel="sponsored noopener">'
            f'{html.escape(aff["label"])}</a>{pixel}</div>')


# 記事のタグを、はじめての人にも通じる言い方で見せる（タグそのものは変えない）
TAG_LABELS = {"MNP": "乗り換え", "端末割引": "スマホ割引", "SIMのみ": "SIMだけ", "返却プログラム": "返却が条件",
              "一括1円": "本体1円", "事務手数料無料": "手数料0円"}
# このタグがある記事をキャンペーンとして扱い、ないものはお知らせ（障害・料金改定など）として一覧を分ける
DEAL_TAGS = {"MNP", "端末割引", "ポイント還元", "SIMのみ", "返却プログラム", "割引", "一括1円", "事務手数料無料",
             "残高還元", "キャッシュバック"}
# 記事に出てきた言葉だけを「ことばの説明」に並べる（探す語, 見出し, 説明）
GLOSSARY = [
    (r"MNP|乗り換え", "乗り換え（MNP）", "いまの電話番号のまま、携帯会社を変えること。"),
    (r"一括1円", "一括1円", "スマホ本体を1円で買い切ること。返す必要はなく、毎月の通信料金は別にかかります。"),
    (r"事務手数料", "事務手数料", "契約のときに1回だけ払うお金。ふつう3,850円ほど。"),
    (r"シンプル3", "シンプル3 S・M・L", "ワイモバイルの料金プラン。Mは30GBで月4,378円（割引なし）。"),
    (r"認定中古", "認定中古", "携帯会社が動作を点検した中古のスマホ。"),
    (r"eSIM", "eSIM", "カードを入れ替えず、スマホの中に契約情報を書き込む方式。"),
    (r"格安SIM", "格安SIM", "大手の回線を借りて、安く提供している携帯サービス。"),
    (r"返却", "返却プログラム", "スマホを2年ほどで返すと、残りの分割払いがなくなる買い方。"),
]


def glossary_html(text, limit=6):
    """本文に出てくる言葉だけの、短い説明の表。"""
    rows = "".join(f"<div><dt>{name}</dt><dd>{desc}</dd></div>"
                   for pat, name, desc in [g for g in GLOSSARY if re.search(g[0], text)][:limit])
    return f'<section class="words"><h2>ことばの意味</h2><dl>{rows}</dl></section>' if rows else ""


def tag_list(article, limit=None):
    return "".join(f'<span class="tag">{html.escape(TAG_LABELS.get(t, t))}</span>'
                   for t in [t for t in article["tags"] if t][:limit])


def day_label(iso):
    """2027-01-12 → 2027年1月12日（火）"""
    d = date.fromisoformat(iso)
    return f"{d.year}年{d.month}月{d.day}日（{'月火水木金土日'[d.weekday()]}）"


# ナビに最初から並べる会社の数（残りは「ほかの会社」を開くと出る）
NAV_CARRIERS = 9


def deadline_badge(article):
    end = article.get("end")
    if not end:
        return ""
    try:
        days = (date.fromisoformat(end) - today()).days
    except ValueError:
        return ""
    if days < 0:
        return '<span class="badge badge-ended">終了しました</span>'
    note = "（今日）" if days == 0 else ""
    return f'<span class="badge">{day_label(end)}まで{note}</span>'


# SNS で共有したときのカード画像（scripts/make_ogp.py が static/ogp/ に作る 1200×630 の PNG）
DEFAULT_OGP = "static/ogp/default.png"


def page_url(path):
    """外から見える最終URL。Cloudflare は .html 付きのURLを拡張子なしへ 307 で飛ばすので、
    canonical / og:url / サイトマップ / SNSに載せるURLは最初から拡張子なしにそろえる。"""
    path = path[:-5] if path.endswith(".html") else path
    if path == "index" or path.endswith("/index"):
        path = path[:-5]
    return SITE_URL + path


def ogp_image(slug):
    """記事のカード画像のURL。まだ作っていなければサイト共通の画像にする。"""
    path = f"static/ogp/{slug}.png"
    return SITE_URL + (path if (ROOT / path).exists() else DEFAULT_OGP)


# X などで共有したときのカード画像に、引用元（各社公式ページ）の og:image を使うか。
# False にすると、すべての記事で自動生成のカード画像（static/ogp/*.png）に戻る。
OGP_USE_SOURCE_IMAGE = True


def card_image(article):
    """記事のカード画像（URL, 幅, 高さ）。scripts/fetch_source_image.py が確かめた公式画像
    （image_size が入っているもの）があればそれを、なければ自動生成のカード画像を使う。"""
    size = article.get("image_size", "")
    if OGP_USE_SOURCE_IMAGE and article.get("image") and re.fullmatch(r"\d+x\d+", size):
        w, h = size.split("x")
        return article["image"], w, h
    return ogp_image(article["slug"]), "1200", "630"


def json_ld(*items):
    """検索エンジン向けの構造化データ（JSON-LD）。"""
    return "".join('<script type="application/ld+json">'
                   + json.dumps(i, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>"
                   for i in items)


def head_extras():
    out = []
    if GOOGLE_SITE_VERIFICATION:
        out.append(f'<meta name="google-site-verification" content="{html.escape(GOOGLE_SITE_VERIFICATION)}">')
    if BING_SITE_VERIFICATION:
        out.append(f'<meta name="msvalidate.01" content="{html.escape(BING_SITE_VERIFICATION)}">')
    return "\n".join(out)


def beacon():
    if not CF_BEACON_TOKEN:
        return ""
    return ("<script defer src=\"https://static.cloudflareinsights.com/beacon.min.js\" "
            f"data-cf-beacon='{{\"token\": \"{html.escape(CF_BEACON_TOKEN)}\"}}'></script>")


def adsense():
    if not ADSENSE_CLIENT:
        return ""
    return ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
            f'?client={html.escape(ADSENSE_CLIENT)}" crossorigin="anonymous"></script>')


def a8_linkmgr():
    if not A8_LINKMGR_ID:
        return ""
    return ('<script src="https://statics.8me.jp/a8link/a8linkmgr.js"></script>\n'
            f'<script>a8linkmgr({{"config_id": "{html.escape(A8_LINKMGR_ID)}"}});</script>')


def jp_date(d):
    """2026-11-30 → 11月30日"""
    return f"{int(d[5:7])}月{int(d[8:10])}日"


def seo_title(a):
    """検索結果に出るタイトル。前付けの seo_title: で上書きでき、なければ「いつまで」が分かるよう終了日を足す。"""
    if a.get("seo_title"):
        return a["seo_title"]
    t = a["title"]
    if a.get("end") and "まで" not in t and "終了" not in t:
        t += f"【{jp_date(a['end'])}まで】"
    return t


def is_open(a, on=None):
    """開催中か。終了日がなければ公開から45日以内を開催中とみなす。"""
    on = on or today()
    if a.get("end"):
        try:
            return date.fromisoformat(a["end"]) >= on
        except ValueError:
            return False
    return (on - date.fromisoformat(a["date"])).days <= 45


def iso_time(a):
    return f"{a['date']}T{a.get('time') or '00:00'}:00+09:00"


PUBLISHER = {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL,
             "logo": {"@type": "ImageObject", "url": SITE_URL + "static/favicon.svg"}}


def mnp_banner(path):
    """ヘッダー直下に出す「今MNPするなら？」の大きなバナー（TOP5ページ自身には出さない）。"""
    items = MNP_TOP5.get("items", [])
    if path == MNP_PATH or not items:
        return ""
    top = items[0]
    pick = MNP_TOP5.get("pick")
    upd = MNP_TOP5["updated"]
    row = '<span class="mnp-hero-row"><span class="mnp-hero-who">{}</span><strong>{}</strong><span class="mnp-hero-what">{}</span></span>'
    return (f'<div class="mnp-hero"><div class="wrap"><a class="mnp-hero-link" href="{{root}}{MNP_PATH}">'
            f'<span class="mnp-hero-title">今MNPするなら？<small>MNP＝いまの電話番号のまま、携帯会社を変えること</small></span>'
            f'<span class="mnp-hero-rows">'
            + row.format("いまのスマホのまま、毎月を安く", html.escape(top["carrier"]),
                         f'いちばん安い。最初の1年で合計<span class="yen">{first_year(top):,}円</span>')
            + (row.format("スマホ本体も安く買いたい", html.escape(pick["carrier"]),
                          f'管理人のイチオシ。{html.escape(pick["headline"])}') if pick else "")
            + f'</span><span class="mnp-hero-cta">乗り換えTOP5を見る</span>'
            f'<span class="mnp-hero-date">毎朝見直し。順位が最後に変わった日は{int(upd[5:7])}月{int(upd[8:10])}日</span>'
            f'</a></div></div>')


def fee_of(item):
    """契約の手数料（金額, 説明）。手数料無料に期限（fee_end）があり、それを過ぎたら通常の額（fee_normal）に戻す。"""
    if item.get("fee_end") and date.fromisoformat(item["fee_end"]) < today():
        return item["fee_normal"], f'{item["fee_normal"]:,}円'
    return item.get("fee", 0), item.get("fee_text", "")


def first_year(item):
    """最初の1年に払う合計。割引後の料金12カ月分＋契約時の手数料。"""
    return item["cost_year"] + fee_of(item)[0]


def page(title, main, description=SITE_DESC, sidebar="", path="", image="", head="", image_size=("1200", "630"),
         noindex=False):
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{adsense()}
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{page_url(path)}">
<meta name="robots" content="{'noindex' if noindex else 'max-image-preview:large'}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{page_url(path)}">
<meta property="og:type" content="{'article' if path.startswith('articles/') else 'website'}">
<meta property="og:image" content="{html.escape(image or SITE_URL + DEFAULT_OGP)}">
<meta property="og:image:width" content="{image_size[0]}">
<meta property="og:image:height" content="{image_size[1]}">
<meta property="og:image:alt" content="{html.escape(title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{html.escape(image or SITE_URL + DEFAULT_OGP)}">
<meta name="twitter:site" content="@simsokuho">
<link rel="alternate" type="application/rss+xml" title="{SITE_NAME}" href="{SITE_URL}feed.xml">
{head_extras()}
{head}
<link rel="icon" href="{{root}}static/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;700;900&display=swap">
<link rel="stylesheet" href="{{root}}static/style.css">
<script>(function(h){{if(/\\.workers\\.dev$/.test(h)||h==="www.{SITE_HOST}")location.replace("https://{SITE_HOST}"+location.pathname+location.search+location.hash);}})(location.hostname);</script>
<script>try{{var t=localStorage.getItem("theme");if(t)document.documentElement.dataset.theme=t;}}catch(e){{}}</script>
</head>
<body data-root="{{root}}" data-slug="{path[9:-5] if path.startswith('articles/') else ''}">
<header class="site-header">
  <div class="wrap header-inner">
    <a class="logo" href="{{root}}index.html" aria-label="{SITE_NAME} トップへ">
      <svg class="logo-icon" viewBox="0 0 40 48" aria-hidden="true">
        <defs><linearGradient id="logo-grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" class="logo-stop-a"/><stop offset="1" class="logo-stop-b"/>
        </linearGradient></defs>
        <path d="M8 1h20l11 11v27a8 8 0 0 1-8 8H8a8 8 0 0 1-8-8V9a8 8 0 0 1 8-8z" fill="url(#logo-grad)"/>
        <path class="logo-bolt" d="M23 8 11 27h8l-3 13 13-20h-8z"/>
      </svg>
      <span class="logo-text"><span class="logo-sim">SIM</span><span class="logo-toku">トク</span><span class="logo-news">速報</span></span>
    </a>
    <p class="tagline">携帯会社のキャンペーンを毎日チェック</p>
    <button class="theme-toggle" type="button" aria-label="ダークモード切り替え" onclick="toggleTheme()">
      <span class="icon-dark">🌙 ダーク</span><span class="icon-light">☀️ ライト</span>
    </button>
  </div>
  {mnp_banner(path)}
  <nav class="carrier-nav"><div class="wrap">{{nav}}</div></nav>
</header>
<div class="wrap layout">
  <main>{main}</main>
  <aside class="sidebar">{sidebar}</aside>
</div>
<footer class="site-footer"><div class="wrap">
  <p>掲載内容は記事公開時点の情報です。最新の条件は必ず各社公式サイトでご確認ください。</p>
  <p class="footer-links"><a href="{{root}}guide/index.html">はじめての方へ</a>{"".join(f'<a href="{{root}}{slug}.html">{name}</a>' for slug, name in FOOTER_PAGES)}<a href="{SITE_URL}feed.xml">RSS</a></p>
  <p>&copy; {today().year} {SITE_NAME}</p>
</div></footer>
<script>
function toggleTheme() {{
  var root = document.documentElement;
  var dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try {{ localStorage.setItem("theme", root.dataset.theme); }} catch (e) {{}}
}}
</script>
<script src="{{root}}static/sidebar.js" defer></script>
{beacon()}
{a8_linkmgr()}
</body>
</html>"""


# サイト内リンク（相対パスか https://simsoku.com/ で始まるもの）の .html を外す。
# Cloudflare は .html 付きURLを拡張子なしへ 307 で飛ばすので、内部リンクも canonical と同じ
# 拡張子なしのURLにそろえ、Google が .html 版を「代替ページ」として拾わないようにする。
INTERNAL_HTML_LINK = re.compile(r'href="((?:' + re.escape(SITE_URL) + r'|(?![a-zA-Z][a-zA-Z0-9+.-]*:|//))[^"#?]*?)\.html(?=[#?"])')


def clean_link(m):
    path = m.group(1)
    if path == "index" or path.endswith("/index"):
        path = path[:-5]
    return f'href="{path or "./"}'


def render(template, root, nav):
    return INTERNAL_HTML_LINK.sub(clean_link, template.replace("{root}", root).replace("{nav}", nav))


def x_recent_posts(articles, handle, limit=3):
    """X の埋め込みが読み込めないとき用の、最近の投稿（記事紹介ポスト）の一覧。"""
    items = []
    for a in articles[:limit]:
        head = f"【{a['carrier']}】" if a.get("carrier") and not a["title"].startswith(a["carrier"]) else ""
        point = f"<br>▶ {html.escape(a['thumb'])}" if a.get("thumb") else ""
        items.append(
            f'<li class="x-post"><p class="x-post-head"><span class="x-post-name">{SITE_NAME}</span>'
            f'<span class="x-post-id">@{html.escape(handle)} · {int(a["date"][5:7])}月{int(a["date"][8:10])}日</span></p>'
            f'<p class="x-post-text">{html.escape(head + a["title"])}{point}</p>'
            f'<a class="x-post-link" href="{{root}}articles/{a["slug"]}.html">記事を読む</a></li>')
    return f'<ul class="x-posts">{"".join(items)}</ul>'


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "articles").mkdir(parents=True)
    (OUT / "carrier").mkdir()
    (OUT / "category").mkdir()
    (OUT / "guide").mkdir()
    shutil.copytree(ROOT / "static", OUT / "static")

    articles = []
    for path in CONTENT.glob("*.md"):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        meta["slug"] = path.stem
        meta["body"] = markdown_to_html(body)
        articles.append(meta)
    articles.sort(key=lambda a: (a["date"], a.get("time", "")), reverse=True)

    # サイドバーのランキング・おすすめ用の記事データ（新しい順）
    (OUT / "data").mkdir()
    (OUT / "data" / "articles.json").write_text(json.dumps([
        {"slug": a["slug"], "title": a["title"], "carrier": a["carrier"], "tags": a["tags"], "end": a.get("end", ""),
         "thumb": a.get("thumb", a["carrier"]), "image": a.get("image", ""), "eyecatch": eyecatch_path(a),
         "bg": CARRIER_COLORS.get(a["carrier"], DEFAULT_COLOR)[0], "fg": CARRIER_COLORS.get(a["carrier"], DEFAULT_COLOR)[1]}
        for a in articles], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    carriers = sorted({a["carrier"] for a in articles},
                      key=lambda c: (list(CARRIER_COLORS).index(c) if c in CARRIER_COLORS else 99, c))
    slug_of = {c: carrier_slug(c) for c in carriers}

    def nav(root, current=None):
        # current: "all"（トップ）か、キャリア名（キャリア別ページ・記事ページ）。該当するリンクを色付きにする
        def cur(key):
            return ' class="is-current" aria-current="page"' if key == current else ""
        links = [f'<a href="{root}index.html"{cur("all")}>新着</a>',
                 f'<a href="{root}{MNP_PATH}"{cur("mnp")}>乗り換えTOP5</a>',
                 f'<a href="{root}{MATOME_PATH}"{cur("matome")}>開催中の一覧</a>',
                 f'<a href="{root}guide/index.html"{cur("guide")}>はじめての方</a>']
        chips = [f'<a href="{root}carrier/{slug_of[c]}.html"{cur(c)}>{html.escape(c)}</a>' for c in carriers]
        main_nav = f'<div class="nav-main">{"".join(links)}</div>'
        if current == "all":  # トップだけ主な会社を開いて見せ、ほかのページは本文がすぐ見えるようにたたむ
            return (f'{main_nav}<div class="nav-carriers"><b>携帯会社から探す</b>{"".join(chips[:NAV_CARRIERS])}</div>'
                    f'<details class="nav-carriers"><summary>ほかの会社</summary><div>{"".join(chips[NAV_CARRIERS:])}</div></details>')
        return (f'{main_nav}<details class="nav-carriers"><summary>携帯会社から探す（ドコモ・au・ワイモバイルなど）</summary>'
                f'<div>{"".join(chips)}</div></details>')

    def card(a, root):
        return f"""<article class="card" data-tags="{html.escape(' '.join(a['tags']))}" data-end="{a.get('end', '') or '9999'}" data-date="{a['date']}">
  <a class="card-link" href="{root}articles/{a['slug']}.html">
    {thumb(a, "thumb-tile")}
    <div class="card-body">
      <h2 class="card-title">{html.escape(a['title'])}</h2>
      <p class="card-lead">{html.escape(a['lead'])}</p>
      <p class="card-meta">{deadline_badge(a) or "<span class=badge>終わる日の発表なし</span>"}</p>
      <p class="card-tags">{tag_list(a, 3)}</p>
    </div>
  </a>
</article>"""

    def plain_list(items, root):
        rows = "".join(f'<li><a href="{root}articles/{a["slug"]}.html">{html.escape(a["title"])}</a>'
                       f'<span>{int(a["date"][:4])}年{int(a["date"][5:7])}月{int(a["date"][8:10])}日</span></li>' for a in items)
        return f'<ul class="plain-list">{rows}</ul>'

    def list_main(items, heading, root, intro="", limit=8):
        """使えるキャンペーン → お知らせ → 終わったもの、の順に分けて並べる。"""
        live = [a for a in items if is_open(a) and DEAL_TAGS & set(a["tags"])]
        news = [a for a in items if is_open(a) and not DEAL_TAGS & set(a["tags"])]
        past = [a for a in items if not is_open(a)]
        out = [f'<h1 class="list-heading">{heading}</h1>', intro]
        out.append('<div class="cards">' + "\n".join(card(a, root) for a in live) + '</div>')
        if len(live) > limit:
            out.append(f'<button class="show-more" type="button">残りの{len(live) - limit}件も見る</button>')
        if news:
            out.append(f'<section class="list-sub"><h2>料金改定・障害などのお知らせ</h2>{plain_list(news[:6], root)}</section>')
            past = sorted(past + news[6:], key=items.index)
        if past:
            out.append(f'<details class="more"><summary>終わったキャンペーンと過去の記事 {len(past)}件</summary>'
                       f'{plain_list(past, root)}</details>')
        return "\n".join(out)

    def in_category(tags):
        return [a for a in articles if tags & set(a["tags"])]

    def related(a, limit=3):
        """同じキャリアの記事と、タグが重なる他社の記事。開催中のものを優先する。"""
        others = [b for b in articles if b["slug"] != a["slug"]]
        same = sorted((b for b in others if b["carrier"] == a["carrier"]),
                      key=lambda b: (not is_open(b), articles.index(b)))[:limit]
        shown = {b["slug"] for b in same}
        mine = set(a["tags"])
        near = sorted((b for b in others if b["slug"] not in shown and b["carrier"] != a["carrier"]
                       and mine & set(b["tags"])),
                      key=lambda b: (not is_open(b), -len(mine & set(b["tags"])), articles.index(b)))[:limit]
        return same, near

    def mini_list(items, root):
        rows = []
        for b in items:
            bg, fg = CARRIER_COLORS.get(b["carrier"], DEFAULT_COLOR)
            rows.append(f'<li><a href="{root}articles/{b["slug"]}.html">{thumb(b, "thumb-mini")}<span class="mini-text">'
                        f'<span class="mini-carrier" style="--tbg:{bg};--tfg:{fg}">{html.escape(b["carrier"])}</span>'
                        f'<span class="mini-title">{html.escape(b["title"])}</span>{deadline_badge(b)}</span></a></li>')
        return f'<ul class="mini-list">{"".join(rows)}</ul>'

    def related_html(a):
        same, near = related(a)
        out = []
        if same:
            out.append(f'<section class="related"><h2>{html.escape(a["carrier"])}のほかの記事</h2>{mini_list(same, "../")}'
                       f'<p class="related-more"><a href="../carrier/{slug_of[a["carrier"]]}.html">'
                       f'{html.escape(a["carrier"])}の記事をすべて見る</a></p></section>')
        if near:
            out.append(f'<section class="related"><h2>あわせて読みたい</h2>{mini_list(near, "../")}</section>')
        out.append(f'<p class="related-more related-matome"><a href="../{MATOME_PATH}">'
                   f'いま開催中のキャンペーンまとめを見る</a></p>')
        return "\n".join(out)

    handle = X_URL.rstrip("/").rsplit("/", 1)[-1]
    # X の投稿タイムライン（X 公式の埋め込み）。static/sidebar.js が近くまでスクロールしたときに読み込み、
    # 読み込めない環境（広告ブロッカーや、X 側で表示されない場合など）では最近の投稿一覧をそのまま見せる。
    x_box = (f'<section class="side-box side-x" id="side-x"><h2>公式X</h2>'
             f'<div class="x-timeline" data-href="https://twitter.com/{html.escape(handle)}">'
             f'{x_recent_posts(articles, handle)}</div>'
             f'<a class="x-follow" href="{html.escape(X_URL)}" target="_blank" rel="noopener">'
             f'<span class="x-logo" aria-hidden="true">𝕏</span>@{html.escape(handle)} をフォロー</a></section>'
             if X_URL else "")
    # 中身は static/sidebar.js が埋める
    ranking_box = ('<section class="side-box side-peach" id="side-ranking"><h2>累計アクセスランキング</h2>'
                   '<ol class="side-ranking"><li class="side-empty">読み込み中…</li></ol></section>')
    recommend_box = ('<section class="side-box side-sky" id="side-recommend"><h2>あなたへのおすすめ</h2>'
                     '<p class="side-note"></p><ul class="side-picks"><li class="side-empty">読み込み中…</li></ul></section>')

    def sidebar(root, home=False):
        soon = [a for a in articles if a.get("end") and 0 <= (date.fromisoformat(a["end"]) - today()).days <= 14]
        soon.sort(key=lambda a: a["end"])
        items = "".join(
            f'<li class="side-item"><a href="{root}articles/{a["slug"]}.html">{thumb(a, "thumb-mini")}'
            f'<span class="side-text">{html.escape(a["title"])}'
            f'<span class="side-date">{day_label(a["end"])[5:]}まで</span></span></a></li>' for a in soon[:5]
        ) or "<li>2週間以内に終わるキャンペーンはありません</li>"
        cs = "".join(f'<li><a href="{root}carrier/{slug_of[c]}.html">{html.escape(c)}</a></li>' for c in carriers)
        cats = "".join(
            f'<li><a href="{root}category/{slug}.html">{html.escape(name)}'
            f'<span class="count">{len(in_category(tags))}</span></a></li>'
            for slug, name, tags in CATEGORIES if in_category(tags))
        repeat = "" if home else (f'<section class="side-box side-pink"><h2>終了日が近いもの</h2><ul>{items}</ul><p class="related-more"><a href="{root}{MATOME_PATH}">開催中の一覧を見る</a></p></section>'
                + recommend_box)
        return (repeat + ranking_box +
                f'<section class="side-box side-lavender"><h2>カテゴリ</h2><ul class="side-categories">{cats}</ul></section>'
                f'<section class="side-box side-mint"><h2>キャリア・サービス別</h2><ul class="side-carriers">{cs}</ul></section>'
                + x_box)

    site_ld = {"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME, "url": SITE_URL,
               "description": SITE_DESC, "inLanguage": "ja", "publisher": PUBLISHER}
    open_count = sum(is_open(a) for a in articles)
    live_count = sum(is_open(a) and bool(DEAL_TAGS & set(a["tags"])) for a in articles)
    picks = [("", "すべて"), ("iPhone", "iPhoneを安く"), ("Android", "Androidを安く"), ("SIMのみ", "スマホはそのまま、料金を安く"),
             ("ポイント還元", "ポイントをもらう")]
    home_intro = (
        f'<p class="list-intro">いま使えるキャンペーンは{live_count}件です。終わったものは下にまとめています。</p>'
        '<div class="filter"><p>何をしたいですか？</p><div class="filter-tags">'
        + "".join(f'<button type="button" data-tag="{t}" aria-pressed="{str(not t).lower()}">{n}</button>' for t, n in picks)
        + '</div><p>並べ方</p><div class="filter-sort"><button type="button" data-sort="date" aria-pressed="true">新しい順</button>'
        '<button type="button" data-sort="end" aria-pressed="false">終わる日が近い順</button></div></div>'
        '<p class="first-links">はじめての方は <a href="guide/mnp-howto.html">乗り換えの手順</a>、'
        f'ドコモなどから移るのが不安な方は <a href="{MNP_PATH}#worry">解約料・メール・家族割の答え</a> をどうぞ。</p>')
    index = page(SITE_NAME, list_main(articles, "新着キャンペーン", "", home_intro), sidebar=sidebar("", home=True), path="",
                 head=json_ld(site_ld))
    (OUT / "index.html").write_text(render(index, "", nav("", "all")), encoding="utf-8")

    for c in carriers:
        items = [a for a in articles if a["carrier"] == c]
        aff = affiliate_for(c)
        intro = (f'<p class="list-intro">{html.escape(CARRIER_INFO[c])}</p>' if c in CARRIER_INFO else "")
        intro += PR_NOTE.format("このページ") + cta_box(aff) if aff else ""
        p = page(f"{c}のキャンペーン | {SITE_NAME}", list_main(items, f"{html.escape(c)}のキャンペーン", "../", intro),
                 sidebar=sidebar("../"), path=f"carrier/{slug_of[c]}.html")
        (OUT / "carrier" / f"{slug_of[c]}.html").write_text(render(p, "../", nav("../", c)), encoding="utf-8")

    for slug, name, tags in CATEGORIES:
        items = in_category(tags)
        if not items:
            continue
        intro = f'<p class="list-intro">{inline(CATEGORY_INTRO[slug])}</p>' if slug in CATEGORY_INTRO else ""
        p = page(f"{name}のキャンペーン | {SITE_NAME}", list_main(items, f"{html.escape(name)}のキャンペーン", "../", intro),
                 sidebar=sidebar("../"), path=f"category/{slug}.html")
        (OUT / "category" / f"{slug}.html").write_text(render(p, "../", nav("../")), encoding="utf-8")

    for a in articles:
        tags = tag_list(a)
        period = f'<p class="period">キャンペーン期間：{html.escape(a["period"])}</p>' if a.get("period") else ""
        source = (f'<p class="source">公式情報：<a href="{html.escape(a["source"])}" target="_blank" rel="noopener">'
                  f'{html.escape(a["source"])}</a></p>') if a.get("source") else ""
        credit = (f'<p class="credit">画像：{html.escape(a["image_credit"])}</p>'
                  if a.get("image") and a.get("image_credit") else "")
        aff = affiliate_for(a["carrier"], a)
        ended_days = (today() - date.fromisoformat(a["end"])).days if a.get("end") else -1
        ended = (f'<div class="ended-note">このキャンペーンは{jp_date(a["end"])}に終了しました。'
                 f'いま開催中のものは<a href="../{MATOME_PATH}">開催中まとめ</a>や'
                 f'<a href="../carrier/{slug_of[a["carrier"]]}.html">{html.escape(a["carrier"])}の記事一覧</a>をご覧ください。</div>'
                 if ended_days > 0 else "")
        point = (f'<aside class="editor-point"><h2>SIMトク速報のひとこと</h2><p>{inline(a["point"])}</p></aside>'
                 if a.get("point") else "")
        # 「いくらかかる？」は前付け cost_*（あるときだけ）。本文より先に、払う額と使えない人を見せる
        cost = "".join(f"<dt>{label}</dt><dd>{keep_yen(inline(a[key]))}</dd>" for key, label in (
            ("cost_phone", "スマホ本体"), ("cost_fee", "契約の手数料"), ("cost_month", "毎月の料金"),
            ("cost_total", "最初の1年の合計"), ("cost_who", "使える人"), ("cost_exclude", "使えない人"), ("cost_until", "いつまで")) if a.get(key))
        cost = f'<section class="cost-box"><h2>結局いくらかかる？</h2><dl>{cost}</dl></section>' if cost else ""
        words = glossary_html(a["title"] + a["body"], 4)
        # 「結局いくら」の表がある記事は、同じ内容の先頭の箇条書きをくり返さない
        body = re.sub(r"^\s*<ul>.*?</ul>", "", a["body"], count=1, flags=re.S) if cost else a["body"]
        main_html = f"""<article class="article">
  <p class="article-meta"><time>{a['date'].replace('-', '/')} {a.get('time', '')}</time>{deadline_badge(a)}</p>
  <h1 class="article-title">{html.escape(a['title'])}</h1>
  {PR_NOTE.format("本記事") if aff or A8_LINKMGR_ID else ""}
  {ended}
  {cost}
  {words if cost else ""}
  {thumb(a).replace('class="thumb"', 'class="thumb thumb-large"')}
  {credit}
  {"" if cost else period}
  {point}
  {"" if cost else words}
  <div class="article-body">{body}</div>
  {cta_box(aff) if aff else ""}
  {source}
  <p class="card-tags">{tags}</p>
  {related_html(a)}
  <p class="back"><a href="../index.html">← 記事一覧へ戻る</a></p>
</article>"""
        url = page_url(f"articles/{a['slug']}")
        article_ld = {
            "@context": "https://schema.org", "@type": "NewsArticle",
            "mainEntityOfPage": {"@type": "WebPage", "@id": url},
            "headline": a["title"], "description": a["lead"],
            "image": list(dict.fromkeys([card_image(a)[0], ogp_image(a["slug"])] + ([a["image"]] if a.get("image") else []))),
            "datePublished": iso_time(a), "dateModified": a.get("updated") and f"{a['updated']}T00:00:00+09:00" or iso_time(a),
            "author": {"@type": "Organization", "name": f"{SITE_NAME}編集部", "url": page_url("about")},
            "publisher": PUBLISHER, "keywords": ", ".join([a["carrier"]] + a["tags"]), "inLanguage": "ja",
        }
        crumbs = [("トップ", SITE_URL), (a["carrier"], page_url(f"carrier/{slug_of[a['carrier']]}")),
                  (a["title"], url)]
        crumb_ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]}
        card, cw, ch = card_image(a)
        p = page(f"{seo_title(a)} | {SITE_NAME}", main_html, a["lead"], sidebar("../"),
                 path=f"articles/{a['slug']}.html", image=card, head=json_ld(article_ld, crumb_ld),
                 image_size=(cw, ch), noindex=is_noindex(a))
        (OUT / "articles" / f"{a['slug']}.html").write_text(render(p, "../", nav("../")), encoding="utf-8")

    for path in sorted(PAGES.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        main_html = (f'<article class="article static-page"><h1 class="article-title">{html.escape(meta["title"])}</h1>'
                     f'<div class="article-body">{markdown_to_html(body)}</div></article>')
        p = page(f"{meta['title']} | {SITE_NAME}", main_html, meta.get("description", SITE_DESC),
                 sidebar(""), path=f"{path.stem}.html")
        (OUT / f"{path.stem}.html").write_text(render(p, "", nav("")), encoding="utf-8")

    # 解説ガイド（/guide/<slug>）と一覧（/guide/）
    guides = []
    for path in GUIDES.glob("*.md"):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        meta["slug"], meta["body"] = path.stem, body
        guides.append(meta)
    guides.sort(key=lambda g: int(g.get("order", 99)))
    for g in guides:
        main_html = (f'<article class="article static-page guide"><p class="article-meta">はじめての方へ（ガイド）</p>'
                     f'<h1 class="article-title">{html.escape(g["title"])}</h1>'
                     f'<p class="lead">{html.escape(g["description"])}</p>'
                     f'<div class="article-body">{markdown_to_html(g["body"])}</div>'
                     f'<p class="back"><a href="index.html">← ガイドの一覧へ</a></p></article>')
        g_ld = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"],
                "description": g["description"], "inLanguage": "ja", "publisher": PUBLISHER,
                "author": {"@type": "Organization", "name": f"{SITE_NAME}編集部", "url": page_url("about")},
                "mainEntityOfPage": page_url(f"guide/{g['slug']}")}
        p = page(f"{g['title']} | {SITE_NAME}", main_html, g["description"], sidebar("../"),
                 path=f"guide/{g['slug']}.html", head=json_ld(g_ld))
        (OUT / "guide" / f"{g['slug']}.html").write_text(render(p, "../", nav("../", "guide")), encoding="utf-8")
    guide_items = "".join(f'<li><a href="{g["slug"]}.html"><strong>{html.escape(g["title"])}</strong>'
                          f'<span>{html.escape(g["description"])}</span></a></li>' for g in guides)
    guide_main = ('<article class="article static-page"><h1 class="article-title">はじめての方へ</h1>'
                  '<p>携帯のキャンペーンを上手に使うための基本を、SIMトク速報編集部がまとめました。'
                  '記事を読む前に、まずはここから目を通してみてください。</p>'
                  f'<ul class="guide-list">{guide_items}</ul>'
                  '<p>当サイトの方針や記事の作り方は<a href="../about.html">運営者情報</a>をご覧ください。</p></article>')
    p = page(f"はじめての方へ（ガイド） | {SITE_NAME}", guide_main,
             "携帯キャンペーンで損しないためのチェックポイントや、乗り換え（MNP）の手順など、SIMトク速報のガイド一覧です。",
             sidebar("../"), path="guide/index.html")
    (OUT / "guide" / "index.html").write_text(render(p, "../", nav("../", "guide")), encoding="utf-8")

    # 開催中キャンペーンのまとめ（毎日の再ビルドで中身と日付が更新される）
    now = today()
    open_items = [a for a in articles if is_open(a, now)]
    soon = sorted((a for a in open_items if a.get("end") and (date.fromisoformat(a["end"]) - now).days <= 7),
                  key=lambda a: a["end"])

    def matome_table(items):
        rows = "".join(
            f'<tr><td><a href="articles/{a["slug"]}.html">{html.escape(a["title"])}</a></td>'
            f'<td class="nowrap">{jp_date(a["end"]) + "まで" if a.get("end") else "未定"}</td></tr>'
            for a in items)
        return ('<div class="table-wrap"><table class="matome-table"><thead><tr><th>キャンペーン</th><th>終了日</th>'
                f'</tr></thead><tbody>{rows}</tbody></table></div>')

    sections = []
    if soon:
        sections.append(f'<h2 id="soon">まもなく終了（7日以内）</h2>{matome_table(soon)}')
    toc = []
    for c in carriers:
        items = [a for a in open_items if a["carrier"] == c]
        if not items:
            continue
        items.sort(key=lambda a: (a.get("end") or "9999", a["date"]))
        toc.append(f'<a href="#c-{slug_of[c]}">{html.escape(c)}（{len(items)}）</a>')
        sections.append(f'<h2 id="c-{slug_of[c]}">{html.escape(c)}のキャンペーン</h2>{matome_table(items)}'
                        f'<p class="related-more"><a href="carrier/{slug_of[c]}.html">{html.escape(c)}の記事一覧</a></p>')
    matome_title = f"【{now.year}年{now.month}月】開催中のSIM・スマホのキャンペーンまとめ"
    matome_desc = (f"{now.month}月{now.day}日時点で開催中の携帯各社のキャンペーン{len(open_items)}件を、"
                   "キャリア別・終了日順にまとめました。乗り換え（MNP）特典、端末割引、ポイント還元を毎日更新しています。")
    matome_main = (f'<article class="article matome"><h1 class="article-title">{matome_title}</h1>'
                   f'<p class="article-meta"><time datetime="{now.isoformat()}">{now.year}/{now.month}/{now.day} 更新</time></p>'
                   f'<p>{html.escape(matome_desc)}終了日が近い順に並べています。条件は必ず各社の公式サイトで確認してください。</p>'
                   f'<nav class="matome-toc">{"".join(toc)}</nav>'
                   f'<div class="article-body">{"".join(sections)}</div></article>')
    matome_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": matome_title,
                 "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": page_url(f"articles/{a['slug']}")}
                                     for i, a in enumerate(open_items)]}
    p = page(f"{matome_title} | {SITE_NAME}", matome_main, matome_desc, sidebar(""), path=MATOME_PATH,
             head=json_ld(matome_ld))
    (OUT / MATOME_PATH).write_text(render(p, "", nav("", "matome")), encoding="utf-8")

    # 「今MNPするなら？」おすすめTOP5（mnp_top5.json の順に1位〜5位）
    slugs = {a["slug"] for a in articles}
    upd = MNP_TOP5["updated"]
    mnp_title = f"今MNPするなら？乗り換えおすすめTOP5【{int(upd[:4])}年{int(upd[5:7])}月】"
    mnp_desc = ("いま他社から乗り換える（MNP）ならどこがおトク？キャッシュバックや割引の大きさだけでなく、"
                "毎月の維持費とのバランスで選んだおすすめキャンペーンを5つに絞って毎日見直しています。")
    ranks, rows = [], []
    top5 = list(enumerate(MNP_TOP5["items"][:5], 1))
    sim_ranks = [i for i, it in top5 if it.get("cost_year")]  # 通信料で比べる順位（端末だけの項目は表に入れない）
    device_links = "、".join(f'{i}位は<a href="#rank{i}">スマホ本体を一緒に買う人向け</a>' for i, it in top5 if not it.get("cost_year"))
    for i, it in top5:
        bg, fg = CARRIER_COLORS.get(it["carrier"], DEFAULT_COLOR)
        lis = "".join(f"<li>{keep_yen(inline(x))}</li>" for x in it.get("points", []))
        links = []
        if it.get("article") in slugs:
            links.append(f'<a href="articles/{it["article"]}.html">くわしい記事を読む</a>')
        if it.get("source"):
            links.append(f'<a href="{html.escape(it["source"])}" target="_blank" rel="noopener">公式サイトで確かめる</a>')
        aff = affiliate_for(it["carrier"])
        until = f'{day_label(it["end"])}まで' if it.get("end") else "受付中（終わる日の発表なし）"
        year = first_year(it)
        if it.get("cost_year"):
            rows.append(f'<li><span class="rank">{i}位</span><a href="#rank{i}">{html.escape(it["carrier"])}</a>'
                        f'<span class="data">{it.get("data", "")}</span><b class="sum" data-year="{year}">{year:,}円</b>'
                        f'<span class="monthly">{html.escape(it.get("monthly_short", ""))}</span>'
                        f'<span class="diff" data-year="{year}"></span></li>')
        ranks.append(
            f'<section class="mnp-rank" id="rank{i}" style="--tbg:{bg};--tfg:{fg}">'
            f'<div class="mnp-rank-head"><span class="mnp-rank-no">{i}<small>位</small></span>'
            f'<span class="mnp-rank-brand">{html.escape(it["carrier"])}</span></div>'
            + (f'<p class="mnp-rank-for">{html.escape(it["for"])}に</p>' if it.get("for") else "")
            + (f'<figure class="mnp-rank-img"><img src="{html.escape(it["image"])}" alt="{html.escape(it["carrier"])}" '
               f'loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.remove()">'
               + (f'<figcaption>画像：{html.escape(it["image_credit"])}</figcaption>' if it.get("image_credit") else "")
               + '</figure>' if it.get("image") else "")
            + f'<h2 class="mnp-rank-benefit">{keep_yen(html.escape(it["benefit"]))}</h2>'
            + '<dl class="mnp-cost">'
            + (f'<div class="mnp-cost-year"><dt>最初の1年の合計</dt><dd>{year:,}円</dd></div>' if it.get("cost_year") else "")
            + f'<div><dt>毎月の料金</dt><dd>{keep_yen(html.escape(it.get("monthly", "")))}</dd></div>'
            + (f'<div><dt>契約の手数料</dt><dd>{keep_yen(html.escape(fee_of(it)[1]))}</dd></div>' if fee_of(it)[1] else "")
            + f'<div><dt>プラン</dt><dd>{html.escape(it.get("plan", ""))}</dd></div>'
            + "".join(f'<div><dt>{html.escape(k)}</dt><dd>{keep_yen(html.escape(v))}</dd></div>' for k, v in it.get("extra", {}).items())
            + f'<div><dt>いつまで</dt><dd>{until}</dd></div></dl>'
            + (f'<h3>使うための条件</h3><ul>{lis}</ul>' if lis else "")
            + f'<details class="more"><summary>このキャンペーンの説明を読む</summary><p>{keep_yen(inline(it.get("summary", "")))}</p>'
            f'<p>キャンペーン名：{html.escape(it["name"])}</p></details>'
            + f'<p class="mnp-rank-links">{"".join(links)}</p>'
            + (cta_box(aff) if aff else "") + "</section>")
    pick = MNP_TOP5.get("pick")
    pick_html = ""
    if pick:
        bg, fg = CARRIER_COLORS.get(pick["carrier"], DEFAULT_COLOR)
        plis = "".join(f"<li>{inline(x)}</li>" for x in pick.get("points", []))
        plinks = []
        if pick.get("article") in slugs:
            plinks.append(f'<a href="articles/{pick["article"]}.html">全機種のお得度を記事で見る</a>')
        if pick.get("source"):
            plinks.append(f'<a href="{html.escape(pick["source"])}" target="_blank" rel="noopener">公式サイトで確認</a>')
        pick_html = (
            f'<section class="mnp-pick" id="pick" style="--tbg:{bg};--tfg:{fg}">'
            f'<p class="mnp-pick-kicker">スマホ本体も買い替えるなら、管理人のオススメは<strong>{html.escape(pick["carrier"])}</strong>です</p>'
            + (f'<figure class="mnp-rank-img"><img src="{html.escape(pick["image"])}" alt="{html.escape(pick["carrier"])}" '
               f'loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.remove()">'
               + (f'<figcaption>画像：{html.escape(pick["image_credit"])}</figcaption>' if pick.get("image_credit") else "")
               + '</figure>' if pick.get("image") else "")
            + f'<p class="mnp-pick-why">TOP5の順位は、いまのスマホのまま使うときの通信料が安い順です。{html.escape(pick["carrier"])}はスマホも一緒に買う場合のおすすめなので、順位とは分けています。</p>'
            f'<h2 class="mnp-rank-benefit">{html.escape(pick["headline"])}</h2>'
            f'<p class="mnp-rank-name">{html.escape(pick.get("name", ""))}</p>'
            + (f'<details class="more"><summary>理由と条件を読む</summary><p>{inline(pick.get("summary", ""))}</p><ul>{plis}</ul></details>' if plis else "")
            + (f'<p class="mnp-pick-comment">選んだ理由（管理人＝このサイトの運営者）：{html.escape(pick["comment"])}</p>' if pick.get("comment") else "")
            + f'<p class="mnp-rank-links">{"".join(plinks)}</p></section>')
    mnp_table = (
        '<section class="compare"><h2>いまのスマホのまま乗り換えるなら、安い順にこの' + f'{len(sim_ranks)}社</h2>'
        '<p class="calc"><label>いまの携帯代 月<input id="now-bill" type="number" inputmode="numeric" value="7000" min="0" step="100">円</label>'
        '<label>人数<input id="now-people" type="number" inputmode="numeric" value="1" min="1" max="10">人</label>'
        '<span>数字を変えると、下の金額も変わります（はじめは例として7,000円・1人）。</span></p>'
        f'<ol class="compare-list">{"".join(rows)}</ol>'
        '<p class="compare-note">大きい数字は最初の1年に払う合計（割引後の料金12カ月分＋契約の手数料）。通話料とスマホ本体の代金は入っていません。'
        + (f'{device_links}のため、表には入れていません。' if device_links else "") + '</p></section>'
        '<script>(function(){var b=document.getElementById("now-bill"),p=document.getElementById("now-people");function f(){var k=Math.max(1,+p.value||1),n=(+b.value||0)*12*k;'
        'document.querySelectorAll(".sum").forEach(function(c){c.textContent=(k*c.dataset.year).toLocaleString()+"円"});'
        'document.querySelectorAll(".diff").forEach(function(c){var d=n-k*c.dataset.year;c.textContent="いまより1年で"+Math.abs(d).toLocaleString()+"円"+(d>=0?"安い":"高い")})}'
        'b.addEventListener("input",f);p.addEventListener("input",f);f()})()</script>')
    worries = [("電話番号は変わりますか？", "変わりません。乗り換え（MNP）の手続きをすれば、いまの番号のまま使えます。"),
               ("ドコモの解約にお金はかかりますか？", "長く使っている回線にはかかりません。契約から1年以内にやめると、1,100円かかることがあります。スマホの分割払いが残っていれば、支払いは続きます。"),
               ("ドコモのメールやdポイントは？", "docomo.ne.jpのアドレスは、解約から31日以内に「ドコモメール持ち運び」を申し込むと月330円で使えます。dポイントは、dアカウントがあれば解約後も使えます。"),
               ("家族の料金は変わりますか？", "家族割が外れて上がることがあります。家族全員の合計で比べてください。")]
    mnp_faq = ('<section class="words" id="worry"><h2>乗り換えの心配ごと</h2><dl>'
               + "".join(f"<div><dt>{q}</dt><dd>{x}</dd></div>" for q, x in worries)
               + '</dl><p class="related-more"><a href="guide/mnp-howto.html">乗り換えの手順を最初から読む</a></p></section>')
    mnp_main = (f'<article class="article mnp-page"><h1 class="article-title">{mnp_title}</h1>'
                f'<p class="article-meta">毎朝見直しています。順位が最後に変わった日：<time datetime="{upd}">{day_label(upd)}</time></p>'
                f'{PR_NOTE.format("このページ") if A8_LINKMGR_ID else ""}'
                '<p>乗り換え（MNP）は、いまの電話番号のまま携帯会社を変えることです。'
                '<strong>最初の1年に払う合計が安い順</strong>に並べました。前にその会社を使った人が対象外になるキャンペーンは入れていません。</p>'
                f'{mnp_table}'
                f'<div class="article-body">{pick_html}{"".join(ranks)}</div>{mnp_faq}'
                f'<p class="related-more related-matome"><a href="{MATOME_PATH}">ほかの開催中キャンペーンもまとめて見る</a></p>'
                '</article>')
    mnp_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": mnp_title,
              "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                   "name": f'{it["carrier"]} {it["benefit"]}'}
                                  for i, it in enumerate(MNP_TOP5["items"][:5])]}
    p = page(f"{mnp_title} | {SITE_NAME}", mnp_main, mnp_desc, sidebar(""), path=MNP_PATH,
             head=json_ld(mnp_ld))
    (OUT / MNP_PATH).write_text(render(p, "", nav("", "mnp")), encoding="utf-8")

    # RSS フィード（新しい20件）
    def rfc822(a):
        return datetime.fromisoformat(iso_time(a)).strftime("%a, %d %b %Y %H:%M:%S +0900")
    feed_items = "".join(
        f"<item><title>{html.escape(a['title'])}</title><link>{page_url("articles/" + a["slug"])}</link>"
        f"<guid isPermaLink=\"true\">{page_url("articles/" + a["slug"])}</guid><pubDate>{rfc822(a)}</pubDate>"
        f"<category>{html.escape(a['carrier'])}</category><description>{html.escape(a['lead'])}</description>"
        f"<enclosure url=\"{ogp_image(a['slug'])}\" type=\"image/png\" length=\"0\"/></item>"
        for a in articles[:20])
    (OUT / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f"<title>{SITE_NAME}</title><link>{SITE_URL}</link><description>{html.escape(SITE_DESC)}</description>"
        f'<language>ja</language><atom:link href="{SITE_URL}feed.xml" rel="self" type="application/rss+xml"/>'
        + (f"<lastBuildDate>{rfc822(articles[0])}</lastBuildDate>" if articles else "")
        + f"{feed_items}</channel></rss>\n", encoding="utf-8")

    missing = page(f"ページが見つかりません | {SITE_NAME}",
                   '<h1 class="list-heading">ページが見つかりません</h1>'
                   '<p>キャンペーンが終了して記事を整理した可能性があります。</p>'
                   '<p><a href="/index.html">トップページへ戻る</a></p>', sidebar=sidebar("/"))
    (OUT / "404.html").write_text(render(missing, "/", nav("/")), encoding="utf-8")

    # 検索エンジン向けのサイトマップと robots.txt
    urls = ["", MNP_PATH, MATOME_PATH] + [f"articles/{a['slug']}.html" for a in articles]
    urls += [f"carrier/{slug_of[c]}.html" for c in carriers]
    urls += [f"category/{slug}.html" for slug, _, tags in CATEGORIES if in_category(tags)]
    urls += [f"{path.stem}.html" for path in sorted(PAGES.glob("*.md"))]
    urls += ["guide/index.html"] + [f"guide/{g['slug']}.html" for g in guides]
    hidden = {f"articles/{a['slug']}.html" for a in articles if is_noindex(a)}
    urls = [u for u in urls if u not in hidden]
    latest = {f"articles/{a['slug']}.html": a.get("updated") or a["date"] for a in articles}
    latest[MATOME_PATH] = now.isoformat()
    latest[MNP_PATH] = MNP_TOP5["updated"]
    entries = "".join(
        f"<url><loc>{page_url(u)}</loc><lastmod>{latest.get(u, articles[0]['date'] if articles else today().isoformat())}</lastmod></url>"
        for u in urls)
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>\n', encoding="utf-8")
    if ADSENSE_CLIENT:
        pub = ADSENSE_CLIENT.removeprefix("ca-")
        (OUT / "ads.txt").write_text(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")
    if INDEXNOW_KEY:
        (OUT / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY, encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}sitemap.xml\n", encoding="utf-8")

    print(f"{len(articles)} 本の記事を docs/ に出力しました")


if __name__ == "__main__":
    main()
