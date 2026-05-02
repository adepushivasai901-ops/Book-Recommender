import os
import requests
import json
import pandas as pd
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer


class RAGPipeline:

    def __init__(self):
        print("Loading dataset...")
        self.df = pd.read_csv("../dataset/books_final_cleaned.csv")

        self.df["combined"] = (
            self.df["title"].fillna("")
            + " "
            + self.df["primary_author"].fillna("")
            + " "
            + self.df["description"].fillna("") 
        )

        print("Loading Sentence-Transformer model...")
        self.embedder = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

        index_path = "../dataset/faiss_index.bin"

        if os.path.exists(index_path):
            print(f"Found saved index at {index_path}. Loading instantly!")
            self.index = faiss.read_index(index_path)
        else:
            print("No saved index found. Generating embeddings for the first time...")
            embeddings = self.embedder.encode(
                self.df["combined"].tolist(), show_progress_bar=True
            )

            embeddings = np.array(embeddings).astype("float32")

            dimension = embeddings.shape[1]
            self.index = faiss.IndexFlatL2(dimension)
            self.index.add(embeddings)

            print(f"Saving index to {index_path}...")
            faiss.write_index(self.index, index_path)

    # ------------------------------------------------------------------
    # NEW: The HyDE Generator
    # ------------------------------------------------------------------
    def _generate_hyde_document(self, query):
        print(f"🧠 HyDE: Imagining a perfect book for '{query}'...")
        try:
            # We ping your local Llama 3.1 to write a fake plot!
            response = requests.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": "llama3.1:8b",
                    "stream": False,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are an expert librarian and author. A user is searching for a book based on a vibe, concept, or description. "
                                "Write a realistic, compelling 100-word plot synopsis for a hypothetical book that PERFECTLY matches their query. "
                                "Do not include a fake title or author. Just write the back-cover plot blurb. "
                                "Use rich, thematic keywords that would appear in real book descriptions."
                            )
                        },
                        {
                            "role": "user",
                            "content": query
                        }
                    ]
                },
                timeout=180
            )
            if response.status_code == 200:
                fake_plot = response.json().get("message", {}).get("content", "").strip()
                print(f"✨ HyDE Imagined: {fake_plot[:100]}...\n")
                return fake_plot
        except Exception as e:
            print(f"⚠️ HyDE Error (Is Ollama running?): {e}")
        
        # Failsafe: If Llama is off, just use the user's short query so the app doesn't break
        return query

    # ------------------------------------------------------------------
    # Query Engine
    # ------------------------------------------------------------------
    def query(self, user_query, exclude_query="", top_k=5):
        query_lower = user_query.lower().strip()

        # 1. Greeting Check
        if query_lower in ["hi", "hello", "hey", "hii"]:
            return {
                "type": "text",
                "response": "Hey 👋 I'm The Librarian. Tell me what kind of books you like.",
            }

        # 2. Author Info Check
        if "tell me about" in query_lower:
            author_name = query_lower.replace("tell me about", "").strip()
            filtered = self.df[self.df["primary_author"].str.lower().str.contains(author_name)]

            if len(filtered) > 0:
                return {"type": "text", "response": f"{author_name.title()} has {len(filtered)} books in our database."}
            else:
                return {"type": "text", "response": "I couldn't find that author in my database."}

        # 3. Author Search Check (Tightened logic so it doesn't trigger on normal sentences)
        if query_lower.startswith("books by ") or query_lower.startswith("by "):
            author_name = query_lower.split("by")[-1].strip()
            filtered = self.df[self.df["primary_author"].str.lower().str.contains(author_name)]

            if len(filtered) > 0:
                formatted = self._format_books(filtered.head(top_k))
                return {"type": "books", "response": formatted}


        # ------------------------------------------------------------------
        # 4. THE MAGIC: Semantic Fallback with HyDE + Anti-Search
        # ------------------------------------------------------------------
        
        # Step A: Expand the user's short query into a rich, hypothetical 100-word plot
        hyde_text = self._generate_hyde_document(user_query)
        
        # Step B: Turn that massive block of text into a vector
        query_embedding = self.embedder.encode([hyde_text])
        
        # Step C: Handle the Anti-Search (Negative Vector)
        if exclude_query:
            # We don't use HyDE here, we just want the raw concept of the excluded words
            negative_embedding = self.embedder.encode([exclude_query])
            
            # Push our HyDE vector away from the negative vector
            query_embedding = query_embedding - (0.65 * negative_embedding)
            
            # Re-normalize the math
            norm = np.linalg.norm(query_embedding)
            if norm > 0:
                query_embedding = query_embedding / norm

        # Step D: Search FAISS
        query_embedding = np.array(query_embedding).astype("float32")
        scores, indices = self.index.search(query_embedding, top_k)

        results = []
        for idx in indices[0]:
            results.append(self.df.iloc[idx])

        formatted = self._format_books(pd.DataFrame(results))
        return {"type": "books", "response": formatted}

    def _format_books(self, books_df):
        """Format book recommendations with descriptions"""
        formatted_books = []
        for _, book in books_df.iterrows():
            actual_description = str(book.get("description", ""))

            formatted_books.append(
                {
                    "title": str(book["title"]),
                    "author": str(book["primary_author"]),
                    "description": actual_description,
                    "rating": float(book["weighted_rating"]),
                    "pages": int(book["num_pages"]),
                    "year": int(book["publication_year"]),
                    "ratings_count": int(book["ratings_count"]),
                }
            )
        return formatted_books