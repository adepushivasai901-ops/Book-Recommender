from flask import Blueprint, request, jsonify, send_from_directory, Response, stream_with_context
import os
import requests
import json
from .services.chat_service import ChatService

main = Blueprint("main", __name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "../../frontend")

chat_service = ChatService()


@main.route("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@main.route("/<path:path>")
def serve_static(path):
    return send_from_directory(FRONTEND_DIR, path)


@main.route("/chat", methods=["POST"])
def chat():
    user_query = request.json.get("message")
    # Grab the excluded words from the frontend
    exclude_query = request.json.get("exclude", "")
    
    # Pass both down to the chat service
    result = chat_service.process_query(user_query, exclude_query)
    return jsonify(result)


@main.route("/explain", methods=["POST"])
def explain():
    data = request.get_json()
    title  = data.get("title", "").strip()
    author = data.get("author", "").strip()
    
    # CHANGED: Safely extract the description sent from the frontend
    description = data.get("description", "").strip()

    if not title:
        return jsonify({"error": "title is required"}), 400

    print(f"EXPLAIN: Generating explanation for '{title}' by '{author}'")

    def generate():
        try:
            response = requests.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": "llama3.1:8b",
                    "stream": True,
                    "options": {"num_predict": 350},
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a warm, knowledgeable literary guide. "
                                "When given a book title, author, and official synopsis, write a compelling 3–4 paragraph explanation covering: "
                                "1) What the book is fundamentally about (plot/premise, based on the synopsis, no spoilers), "
                                "2) The themes, tone, and writing style, "
                                "3) Who would love it and why it matters. "
                                "Write in an engaging, conversational tone — like recommending it to a friend. "
                                "Use plain text only, no markdown. Keep it under 220 words. Do not just repeat the synopsis verbatim."
                            ),
                        },
                        {
                            "role": "user",
                            # CHANGED: Feed the actual plot description to Llama 3.1
                            "content": f'Tell me about "{title}" by {author}.\n\nHere is the official synopsis to base your answer on:\n"{description}"',
                        },
                    ],
                },
                stream=True,
                timeout=60,
            )

            for line in response.iter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line.decode("utf-8"))
                    text = chunk.get("message", {}).get("content", "")
                    if text:
                        safe = text.replace("\n", "{{NL}}")
                        yield f"data: {safe}\n\n"
                    if chunk.get("done"):
                        break
                except Exception:
                    continue

            print(f"EXPLAIN: Done streaming for '{title}'")

        except requests.exceptions.ConnectionError:
            print("EXPLAIN ERROR: Ollama not running")
            yield "data: ERROR: Ollama is not running. Start it with: ollama serve\n\n"
        except Exception as e:
            print(f"EXPLAIN ERROR: {type(e).__name__}: {e}")
            yield "data: ERROR: AI generation failed. Please try again.\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )
@main.route("/compare", methods=["POST"])
def compare_books():
    data = request.get_json()
    
    # Extract the data for both books from the frontend payload
    book1 = data.get("book1", {})
    book2 = data.get("book2", {})

    title1, author1, desc1 = book1.get("title", ""), book1.get("author", ""), book1.get("description", "")
    title2, author2, desc2 = book2.get("title", ""), book2.get("author", ""), book2.get("description", "")

    if not title1 or not title2:
        return jsonify({"error": "Two books are required for a comparison"}), 400

    print(f"COMPARE: Generating debate between '{title1}' and '{title2}'")

    def generate():
        try:
            response = requests.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": "llama3.1:8b",
                    "stream": True,
                    "options": {"num_predict": 400}, # Slightly higher token limit for a two-book analysis
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a sharp, engaging literary referee. A user is torn between two books and needs your help deciding. "
                                "Compare and contrast them based strictly on the provided synopses. "
                                "Structure your response into exactly three sections: "
                                "1) THE MATCHUP: Briefly explain what these two books have in common. "
                                "2) THE DIFFERENCES: Contrast their tone, pacing, world-building, or themes. "
                                "3) THE VERDICT: Conclude with exactly this format: 'Read [Book 1] if you want X... but read [Book 2] if you prefer Y.' "
                                "Keep the total response under 250 words. Be punchy and conversational. Use plain text."
                            ),
                        },
                        {
                            "role": "user",
                            "content": (
                                f"BOOK 1: '{title1}' by {author1}\nSynopsis: {desc1}\n\n"
                                f"BOOK 2: '{title2}' by {author2}\nSynopsis: {desc2}"
                            ),
                        },
                    ],
                },
                stream=True,
                timeout=60,
            )

            for line in response.iter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line.decode("utf-8"))
                    text = chunk.get("message", {}).get("content", "")
                    if text:
                        safe = text.replace("\n", "{{NL}}")
                        yield f"data: {safe}\n\n"
                    if chunk.get("done"):
                        break
                except Exception:
                    continue

            print(f"COMPARE: Done streaming debate for '{title1}' vs '{title2}'")

        except requests.exceptions.ConnectionError:
            yield "data: ERROR: Ollama is not running. Start it with: ollama serve\n\n"
        except Exception as e:
            yield "data: ERROR: AI comparison failed. Please try again.\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )