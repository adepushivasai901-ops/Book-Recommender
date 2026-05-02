from ..rag.pipeline import RAGPipeline
from spellchecker import SpellChecker
import string
import difflib

class ChatService:
    def __init__(self):
        self.rag = RAGPipeline()
        self.spell = SpellChecker()
        
        print("Building custom BookBot vocabulary...")
        try:
            df = self.rag.df
            titles = df['title'].fillna('').astype(str).tolist()
            authors = df['primary_author'].fillna('').astype(str).tolist()
            
            # Combine all text
            all_text = " ".join(titles + authors).lower()
            translator = str.maketrans('', '', string.punctuation)
            clean_text = all_text.translate(translator)
            
            # Extract unique words, ignoring tiny words like 'a' or 'of' to speed things up
            raw_vocab = set(clean_text.split())
            self.book_vocab = [word for word in raw_vocab if len(word) > 2]
            
            print(f"Successfully loaded {len(self.book_vocab)} book terms for direct matching!")
            
        except Exception as e:
            print(f"Warning: Could not load custom book dictionary: {e}")
            self.book_vocab = []

    def clean_and_correct(self, query):
        """Fixes spelling mistakes by checking our database FIRST."""
        query_lower = query.lower()
        
        translator = str.maketrans('', '', string.punctuation)
        clean_string = query_lower.translate(translator)
        
        words = clean_string.split()
        corrected_words = []

        for word in words:
            # 1. If it is spelled perfectly (either in our books or in English), keep it!
            if word in self.book_vocab or self.spell.known([word]):
                corrected_words.append(word)
                continue
            
            # 2. Search OUR DATABASE FIRST!
            # Cutoff=0.75 means it must be a 75% visual match (e.g., "poter" -> "potter" is 90%)
            book_matches = difflib.get_close_matches(word, self.book_vocab, n=1, cutoff=0.75)
            
            if book_matches:
                # We found a match in our book titles/authors!
                corrected_words.append(book_matches[0])
            else:
                # 3. If it's not a book word, fallback to the standard English spellchecker
                correction = self.spell.correction(word)
                corrected_words.append(correction if correction else word)
                
        return " ".join(corrected_words)

    def process_query(self, user_query, exclude_query=""):
        if not user_query:
            return {"error": "Empty query"}

        # Fix typos in BOTH the main query and the excluded words!
        corrected_query = self.clean_and_correct(user_query)
        corrected_exclude = self.clean_and_correct(exclude_query) if exclude_query else ""
        
        if corrected_exclude:
            print(f"📝 Searching: '{corrected_query}' | 🚫 Excl: '{corrected_exclude}'")
        else:
            print(f"📝 Searching: '{corrected_query}'")

        # Send both to pipeline.py (where your math already lives!)
        result = self.rag.query(corrected_query, corrected_exclude)

        return result