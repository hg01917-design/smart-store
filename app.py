from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
from crawler.crawler_1688 import crawl_1688
from crawler.translator import process_title

load_dotenv()

app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/crawl", methods=["POST"])
def crawl():
    data = request.get_json()
    url = data.get("url", "").strip()

    if not url:
        return jsonify({"success": False, "error": "URL을 입력해주세요."})

    if not url.startswith("http"):
        url = "https://" + url

    result = crawl_1688(url)

    if result["success"] and result["title"]:
        result["title_info"] = process_title(result["title"])

    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=False, port=5001)
