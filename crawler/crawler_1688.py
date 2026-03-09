from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from urllib.parse import urlparse
import re
import json
import random
import os
import time

COOKIE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "cookies.json")

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0",
]


def is_chinese_text_image(img_url):
    chinese_indicators = [
        "desc", "detail", "richtext", "content", "info",
        "text", "banner", "promotion", "说明", "详情",
    ]
    url_lower = img_url.lower()
    return any(indicator in url_lower for indicator in chinese_indicators)


def clean_image_url(url):
    if url.startswith("//"):
        url = "https:" + url
    url = re.sub(r'_\d+x\d+\.jpg', '.jpg', url)
    url = re.sub(r'\?.*$', '', url)
    return url


def extract_images_from_script(html):
    images = []
    img_patterns = [
        r'"(?:imageUrl|imgUrl|originalImageURI|fullPathImageURI)"\s*:\s*"((?:https?://|//)[^"]+\.(?:jpg|jpeg|png|webp))"',
        r'"(?:images|imgList)"\s*:\s*\[(.*?)\]',
    ]
    for pattern in img_patterns:
        matches = re.findall(pattern, html, re.DOTALL)
        for match in matches:
            if match.startswith(("http", "//")):
                images.append(clean_image_url(match))
            else:
                urls = re.findall(r'"((?:https?://|//)[^"]+\.(?:jpg|jpeg|png|webp))"', match)
                images.extend([clean_image_url(u) for u in urls])
    return images


VALID_SAME_SITE = {"Strict", "Lax", "None"}


def sanitize_cookies(raw_cookies):
    """Playwright add_cookies()에 맞게 쿠키 정제: name, value, domain, path + sameSite(유효시만)"""
    sanitized = []
    for c in raw_cookies:
        clean = {
            "name": c.get("name", ""),
            "value": c.get("value", ""),
            "domain": c.get("domain", ""),
            "path": c.get("path", "/"),
        }
        same_site = c.get("sameSite", "")
        if same_site in VALID_SAME_SITE:
            clean["sameSite"] = same_site
        sanitized.append(clean)
    return sanitized


def load_cookies():
    """cookies.json 로드. 없으면 None, 만료되었으면 예외 발생"""
    if not os.path.exists(COOKIE_PATH):
        return None

    with open(COOKIE_PATH, "r", encoding="utf-8") as f:
        raw_cookies = json.load(f)

    # 쿠키 만료 체크: expires가 있는 쿠키 중 전부 만료되었는지 확인
    now = time.time()
    expiring = [c for c in raw_cookies if c.get("expires", -1) > 0]
    if expiring and all(c["expires"] < now for c in expiring):
        raise CookieExpiredError()

    return sanitize_cookies(raw_cookies)


class CookieExpiredError(Exception):
    pass


def _add_image(src, seen_urls, image_list):
    """공통 이미지 추가 헬퍼"""
    src = clean_image_url(src)
    if src.startswith("//"):
        src = "https:" + src
    if src.startswith("http") and src not in seen_urls and re.search(r'\.(jpg|jpeg|png|webp)', src, re.I):
        seen_urls.add(src)
        image_list.append({"url": src, "has_chinese": is_chinese_text_image(src)})
        return True
    return False


def crawl_1688(url):
    result = {
        "success": False,
        "url": url,
        "title": "",
        "main_images": [],
        "detail_images": [],
        "error": None,
    }

    parsed = urlparse(url)
    if "1688.com" not in parsed.netloc:
        result["error"] = "1688.com URL이 아닙니다."
        return result

    # 쿠키 로드
    try:
        cookies = load_cookies()
    except CookieExpiredError:
        result["error"] = "쿠키가 만료되었습니다. python3 save_cookies.py 를 실행해서 쿠키를 갱신하세요."
        return result

    if cookies is None:
        result["error"] = (
            "cookies.json 파일이 없습니다. "
            "먼저 python3 save_cookies.py 를 실행해서 1688에 로그인하고 쿠키를 저장하세요."
        )
        return result

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent=random.choice(USER_AGENTS),
                locale="zh-CN",
                extra_http_headers={
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,ko;q=0.7",
                    "Referer": "https://www.1688.com/",
                },
            )
            context.add_cookies(cookies)
            page = context.new_page()

            # 페이지 로드
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)

            # 로그인 상태 확인: 로그인 페이지로 리다이렉트 되었는지 체크
            if "login.1688.com" in page.url:
                browser.close()
                result["error"] = "쿠키가 만료되었습니다. python3 save_cookies.py 를 실행해서 쿠키를 갱신하세요."
                return result
            # 추가 대기: 동적 콘텐츠 렌더링
            page.wait_for_timeout(2000)

            # 스크롤 다운 → lazy-load 이미지 트리거
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1500)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            page.wait_for_timeout(1000)

            html = page.content()
            browser.close()

    except Exception as e:
        result["error"] = f"브라우저 로드 실패: {str(e)}"
        return result

    soup = BeautifulSoup(html, "html.parser")

    # 상품명 추출
    title_tag = soup.find("title")
    if title_tag:
        title = title_tag.get_text(strip=True)
        title = re.sub(r'\s*[-–—]\s*(阿里巴巴|1688).*$', '', title)
        result["title"] = title

    seen_urls = set()

    # === 대표 이미지 ===
    main_selectors = [
        "div.tab-content img",
        "div.main-image img",
        "div.detail-gallery img",
        "ul.nav-gallery-thumbs img",
        "div#dt-tab img",
        "div.offer-attr-list img",
        'img[data-role="thumb"]',
    ]
    for selector in main_selectors:
        for img in soup.select(selector):
            src = img.get("data-src") or img.get("src") or img.get("data-lazy-src") or ""
            if src:
                _add_image(src, seen_urls, result["main_images"])

    main_pattern = r'"(?:originalImageURI|fullPathImageURI)"\s*:\s*"((?:https?://|//)[^"]+)"'
    for match in re.findall(main_pattern, html):
        _add_image(match, seen_urls, result["main_images"])

    # === 상세 이미지 ===
    detail_selectors = [
        "div.detail-descript img",
        "div#desc-lazyload-container img",
        "div.offer-attr-detail img",
        "div.content-detail img",
        "div#J_DivItemDesc img",
        'div[data-role="description"] img',
    ]
    for selector in detail_selectors:
        for img in soup.select(selector):
            src = img.get("data-src") or img.get("src") or img.get("data-lazy-src") or ""
            if src:
                _add_image(src, seen_urls, result["detail_images"])

    # 상세 설명 별도 URL 로드
    desc_url_match = re.search(r'"(?:descriptionUrl|descUrl)"\s*:\s*"((?:https?://|//)[^"]+)"', html)
    if desc_url_match:
        desc_url = desc_url_match.group(1)
        if desc_url.startswith("//"):
            desc_url = "https:" + desc_url
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(user_agent=random.choice(USER_AGENTS))
                if cookies:
                    context.add_cookies(cookies)
                page = context.new_page()
                page.goto(desc_url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(3000)
                desc_html = page.content()
                browser.close()

            # JSONP 응답 처리
            json_match = re.search(r'\{.*\}', desc_html, re.DOTALL)
            if json_match:
                try:
                    desc_data = json.loads(json_match.group())
                    content = desc_data.get("content", "") or desc_data.get("description", "")
                except json.JSONDecodeError:
                    content = desc_html
            else:
                content = desc_html

            desc_soup = BeautifulSoup(content, "html.parser")
            for img in desc_soup.find_all("img"):
                src = img.get("src") or img.get("data-src") or ""
                if src:
                    _add_image(src, seen_urls, result["detail_images"])
        except Exception:
            pass

    # 스크립트 내 잔여 이미지
    script_images = extract_images_from_script(html)
    for src in script_images:
        if src.startswith("//"):
            src = "https:" + src
        if src not in seen_urls and re.search(r'\.(jpg|jpeg|png|webp)', src, re.I):
            if any(skip in src.lower() for skip in ["icon", "logo", "avatar", "favicon", "arrow", "btn"]):
                continue
            _add_image(src, seen_urls, result["detail_images"])

    if result["main_images"] or result["detail_images"]:
        result["success"] = True
    else:
        result["error"] = "이미지를 찾을 수 없습니다. 1688 페이지 구조가 변경되었거나, 로그인이 필요한 페이지일 수 있습니다."

    return result
