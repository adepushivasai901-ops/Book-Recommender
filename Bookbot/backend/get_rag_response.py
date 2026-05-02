def get_rag_response(query):

    query = query.strip().lower()

    # 1️⃣ Greeting detection
    greetings = ["hi", "hello", "hey"]
    if query in greetings:
        return "Hello! 👋 Tell me an author name or type of book you're looking for."

    # 2️⃣ Very short / invalid input
    if len(query.split()) <= 1:
        return "Please ask a complete question like 'books by Dan Brown' or 'best thriller novels'."

    # 3️⃣ Author match check
    matching_authors = df[df["primary_author"].str.lower().str.contains(query, na=False)]

    if not matching_authors.empty:
        results = matching_authors.head(5)

        recommendations = []
        for _, row in results.iterrows():
            recommendations.append(
                f"{row['title']} by {row['primary_author']} (Rating: {row['weighted_rating']})"
            )

        return "Here are books by that author:\n" + "\n".join(recommendations)

    # 4️⃣ If query looks book-related → semantic search
    book_keywords = ["book", "novel", "story", "thriller", "romance", "fantasy", "author"]

    if any(word in query for word in book_keywords):
        query_embedding = model.encode([query])
        D, I = index.search(np.array(query_embedding), k=3)

        results = df.iloc[I[0]]

        recommendations = []
        for _, row in results.iterrows():
            recommendations.append(
                f"{row['title']} by {row['primary_author']} (Rating: {row['weighted_rating']})"
            )

        return "Here are some books you may like:\n" + "\n".join(recommendations)

    # 5️⃣ Otherwise reject politely
    return "I can help with book recommendations. Please ask about books, authors, or genres."