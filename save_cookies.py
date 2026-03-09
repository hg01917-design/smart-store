"""
크롬 브라우저에서 1688 쿠키를 직접 읽어 cookies.json으로 저장
- 크롬에서 1688.com에 미리 로그인해 둔 상태에서 실행
- Mac 기준 크롬 쿠키 DB 경로 사용
"""
import sqlite3
import os
import json
import shutil
import tempfile
import subprocess

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

COOKIE_PATH = os.path.join(os.path.dirname(__file__), "cookies.json")
CHROME_COOKIE_DB = os.path.expanduser(
    "~/Library/Application Support/Google/Chrome/Default/Cookies"
)
TARGET_DOMAINS = [".1688.com", ".taobao.com", ".alibaba.com"]


def get_chrome_decrypt_key():
    """Keychain에서 Chrome Safe Storage 암호화 키 추출 → AES 키 파생"""
    password = subprocess.check_output(
        ["security", "find-generic-password", "-w", "-s", "Chrome Safe Storage", "-a", "Chrome"]
    ).strip()

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA1(),
        length=16,
        salt=b"saltysalt",
        iterations=1003,
    )
    return kdf.derive(password)


def decrypt_value(encrypted_value, key):
    """Chrome 암호화 쿠키 값 복호화 (v10 prefix)"""
    if not encrypted_value:
        return ""

    # v10 = Mac Chrome 암호화 prefix
    if encrypted_value[:3] == b"v10":
        data = encrypted_value[3:]
        if len(data) <= 32:
            return ""
        # 앞 16바이트: salt/nonce, 다음 16바이트: IV, 나머지: AES-CBC ciphertext
        iv = data[16:32]
        ciphertext = data[32:]
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
        decryptor = cipher.decryptor()
        decrypted = decryptor.update(ciphertext) + decryptor.finalize()
        # PKCS7 패딩 제거
        padding_len = decrypted[-1]
        if padding_len > 16:
            return ""
        return decrypted[:-padding_len].decode("utf-8", errors="replace")

    # 암호화 안 된 쿠키
    return encrypted_value.decode("utf-8", errors="replace")


def chrome_epoch_to_unix(chrome_ts):
    """Chrome timestamp(1601-01-01 기준 microseconds) → Unix timestamp(초)"""
    if chrome_ts <= 0:
        return -1
    # Chrome epoch offset: 1601-01-01 ~ 1970-01-01 차이 (microseconds)
    return (chrome_ts - 11644473600000000) / 1000000


SAME_SITE_MAP = {0: "None", 1: "Lax", 2: "Strict"}


def save_cookies():
    # 크롬 쿠키 DB 존재 확인
    if not os.path.exists(CHROME_COOKIE_DB):
        print(f"크롬 쿠키 DB를 찾을 수 없습니다: {CHROME_COOKIE_DB}")
        print("크롬이 설치되어 있는지, 기본 프로필을 사용 중인지 확인하세요.")
        return

    # 복호화 키 가져오기
    try:
        key = get_chrome_decrypt_key()
    except Exception as e:
        print(f"Keychain에서 Chrome 키를 가져오지 못했습니다: {e}")
        print("Mac '키체인 접근' 에서 접근을 허용해주세요.")
        return

    # Chrome이 실행 중이면 DB가 잠겨있으므로 임시 복사본 사용
    tmp_dir = tempfile.mkdtemp()
    tmp_db = os.path.join(tmp_dir, "Cookies")
    shutil.copy2(CHROME_COOKIE_DB, tmp_db)

    try:
        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()

        # 1688 관련 도메인 쿠키만 추출
        placeholders = " OR ".join(["host_key LIKE ?" for _ in TARGET_DOMAINS])
        like_patterns = [f"%{d}" for d in TARGET_DOMAINS]
        cursor.execute(
            f"SELECT host_key, name, encrypted_value, path, expires_utc, "
            f"is_secure, is_httponly, samesite FROM cookies WHERE {placeholders}",
            like_patterns,
        )
        rows = cursor.fetchall()
        conn.close()
    finally:
        shutil.rmtree(tmp_dir)

    if not rows:
        print("1688 관련 쿠키를 찾을 수 없습니다.")
        print("크롬 브라우저에서 먼저 https://www.1688.com 에 로그인하세요.")
        return

    # Playwright add_cookies() 형식으로 변환
    cookies = []
    for host_key, name, encrypted_value, path, expires_utc, is_secure, is_httponly, samesite in rows:
        value = decrypt_value(encrypted_value, key)
        cookies.append({
            "name": name,
            "value": value,
            "domain": host_key,
            "path": path,
            "expires": chrome_epoch_to_unix(expires_utc),
            "httpOnly": bool(is_httponly),
            "secure": bool(is_secure),
            "sameSite": SAME_SITE_MAP.get(samesite, "None"),
        })

    with open(COOKIE_PATH, "w", encoding="utf-8") as f:
        json.dump(cookies, f, ensure_ascii=False, indent=2)

    print(f"\n쿠키 저장 완료: {COOKIE_PATH}")
    print(f"저장된 쿠키 수: {len(cookies)}개")
    print(f"도메인: {', '.join(sorted(set(c['domain'] for c in cookies)))}")


if __name__ == "__main__":
    save_cookies()
