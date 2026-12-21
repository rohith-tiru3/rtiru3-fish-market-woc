# Module 13: AI-ready Data

**Optional** · about 3 hours · after module 6

## Why this matters

The owners want to know whether reviews matter (business question 5), and they want to ask questions of their data in plain English. Both depend on the same thing: clean, well-described, governed data that machine learning models and AI agents can use safely. That is a data engineering job.

## You will learn to

- enrich unstructured text with a sentiment score
- create embeddings and search them by meaning
- answer an analytical question that mixes structured and unstructured data
- expose gold data to an AI agent through MCP, read-only and without personal data

## Tasks

1. **Sentiment.** Add a `sentiment_score` to `fact_reviews`. Start simple (NLTK's VADER) and, if time allows, compare with a small transformer model from Hugging Face. Store the model name and version with the score.
2. **Check the scores against the stars.** Compare `sentiment_score` with the star `rating`, for example average score per rating. Read the reviews where they disagree most. Simple models miss context: "Order arrived late and the salmon was warm." is a 2-star review, yet VADER scores it as mildly positive. Note what you find and whether you trust the score enough for question 5.
3. **Question 5.** For each fish and month, compare average review sentiment with sales in the following month. Plot it. Is there a relationship? Be honest about correlation versus causation.
4. **Embeddings.** Embed review text with a small open model (for example `sentence-transformers/all-MiniLM-L6-v2`) and store the vectors: pgvector, DuckDB's `vss` extension, Chroma, or your platform's vector search.
5. **Semantic search.** Find reviews similar to "the fish was not fresh" and "delivery arrived late". Compare with a keyword search.
6. **An MCP server over gold.** Using the official MCP Python SDK, expose two or three read-only tools, for example:
   - `top_fish_by_revenue(month)`
   - `sales_for_store(store, start_date, end_date)`
   - `search_reviews(query, limit)`
   Connect it to an MCP client (for example Claude Desktop) and ask it a business question.
7. **Guardrails.** The server must connect with the `analyst` role (or equivalent), never return personal data, and limit the rows it returns. Write down what else you would need before a client used this.

## Done when

- [ ] `fact_reviews` has a sentiment score, with the model recorded and checked against the star ratings
- [ ] Question 5 answered with a chart and a short, careful conclusion
- [ ] Review embeddings stored and searchable by meaning
- [ ] An MCP server exposes read-only gold tools and answers a question from a client
- [ ] No personal data is reachable through the server

## Stretch

- Use review photo tags as features alongside sentiment.
- Build a small model that predicts next month's sales per fish, and track its features in a feature table.

## Submit in Google Classroom

Your question 5 chart and conclusion, and a screenshot of an agent answering a question through your MCP server.

## Resources

- VADER sentiment in NLTK: <https://www.nltk.org/howto/sentiment.html>
- Sentence Transformers: <https://www.sbert.net/>
- pgvector: <https://github.com/pgvector/pgvector> · DuckDB vss: <https://duckdb.org/docs/extensions/vss>
- Model Context Protocol: <https://modelcontextprotocol.io/> · Python SDK: <https://github.com/modelcontextprotocol/python-sdk>
