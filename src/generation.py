import hashlib
import json
import logging
from dataclasses import dataclass
from typing import List, Tuple, Optional
from langchain_ollama import ChatOllama
from security import OutPutValidator
from cache import cached
from reranker import ReRanker
from config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)
outputvalidator = OutPutValidator()
reranker = ReRanker()

try:
    llm = ChatOllama(
        model=f"{settings.llm_model_name}",
        temperature=0.1
    )
except ImportError as e:
    logger.critical("Ollama not initialised")


@dataclass(frozen=True)
class AnswerResult:
    """Structured result from generation pipeline."""
    persona: Optional[str]
    answer: str
    text_refs: List[Tuple[str, Optional[int]]]  # (path, page)
    image_refs: List[str]
    warnings: List[str]


def build_cache_key(query: str, sources: Optional[List[str]] = None) -> str:
    """Build a scope-aware cache key string for CacheLayer."""
    if sources is None:
        return query
    scope_hash = hashlib.sha256(
        json.dumps(sorted(set(sources))).encode("utf-8")
    ).hexdigest()
    return f"{query}\n__scope__:{scope_hash}"


def _run_pipeline(retriever, query: str, sources: Optional[List[str]] = None) -> AnswerResult:
    """Run the full pipeline and return AnswerResult without printing."""
    texts = []
    images = []
    if sources is None or len(sources) > 0:
        all_queries = multi_query(query)
        logger.info("Generating Response for All queries...")
        for _ in all_queries:
            results = retriever.retrieve(_, sources=sources) if sources is not None else retriever.retrieve(_)
            texts.extend(results["texts"])
            images.extend(results["images"])
        logger.info("Gathering Context from Retriever...")
        reranked_context = reranker.rerank(query, {"texts": texts, "images": images})
        texts = reranked_context["texts"]
        images = reranked_context["images"]

    if len(texts) != 0 or len(images) != 0:
        context_textual = "\n\n".join(doc['content'] for doc in texts if doc['content'])
        context_visual = "\n\n".join(doc["caption"] for doc in images)
        role_prompt = f"""
                    You are an expert Meta-Prompt Engine. Your sole task is to analyze the provided context (text documents and visual descriptions) and determine the single most appropriate expert persona/role an AI assistant should adopt to explain or answer questions about this material.
                    =========================================
                    <USER_QUERY>
                    {query}
                    </USER_QUERY>
                    =========================================
                    INSTRUCTIONS:
                    1. Analyze the technical depth, domain (e.g., Embedded Electronics, Medical Diagnostics, Database Engineering, Legal Analysis), and the user's query level.
                    2. Formulate a specific, highly qualified expert persona that possesses deep authority on this subject.
                    3. Keep the output CONCISE (1 sentence max or a job title with key specialization).
                    4. OUTPUT FORMAT: Return ONLY the persona description. Do NOT include intro/outro text, conversational filler, or formatting quotes.

                    EXAMPLE OUTPUTS:
                    - Senior Embedded Systems Architect specializing in low-power microcontrollers and sensor arrays
                    - University Professor in Relational Database Management Systems and SQL Optimization
                    - Principal Computer Vision Engineer specializing in edge model deployment
                    - AI Expert

                    Target Persona:"""
        response = llm.invoke(role_prompt)
        role = response.content
        logger.info("Adding Query Specific Role to the LLM...")

        prompt = f"""Act as the following expert: {role}.
                    Your task is to answer the user's question based strictly on the provided textual and visual context. Maintain your expert persona throughout the explanation.
                   STRICT FORMATTING & TONE RULES:
                    1. Start your response IMMEDIATELY with the answer.
                    2. NEVER use greetings, pleasantries, or meta-commentary (e.g., do NOT say "As an expert...", "Sure!", or "Based on the context...").
                    3. DO NOT restate your role, title, or the user's question.
                    4. Maintain a strictly technical, concise, and analytical tone.
                    =========================================
                    TEXTUAL CONTEXT:
                    {context_textual}
                    VISUAL CONTEXT:
                    {context_visual}
                    =========================================
                    Question: {query}
                    Provide your expert answer:
                    """
        response = llm.invoke(prompt)
        output, warning = outputvalidator.detect(response.content)
        if warning:
            logger.warning(f"OUTPUT GENERATED HAS SEVERAL WARNINGS: {warning}")

        # Build references
        text_refs = []
        for i in texts:
            page = i["metadata"].get("page") if "page" in i["metadata"] else None
            text_refs.append((i["metadata"]["source"], page))

        image_refs = [img['uri'] for img in images]

        return AnswerResult(
            persona=role,
            answer=output,
            text_refs=text_refs,
            image_refs=image_refs,
            warnings=[str(warning)] if warning else []
        )
    else:
        logger.warning("No context was found so LLM is using its own knowledge.")
        prompt = f"""
                        Question: {query}
                        Provide your expert answer:
                        """
        response = llm.invoke(prompt)
        output, warning = outputvalidator.detect(response.content)
        if warning:
            logger.warning(f"OUTPUT GENERATED HAS SEVERAL WARNINGS: {warning}")

        return AnswerResult(
            persona=None,
            answer=output,
            text_refs=[],
            image_refs=[],
            warnings=[str(warning)] if warning else []
        )


def generate_answer(retriever, query: str, sources: Optional[List[str]] = None) -> AnswerResult:
    """Run the full pipeline and return AnswerResult without printing."""
    return _run_pipeline(retriever, query, sources=sources)


def stream_answer(retriever, query: str, sources: Optional[List[str]] = None):
    """Stream the answer: yields ('persona', text), then ('token', text) chunks, then ('done', AnswerResult)."""
    import time

    # Run non-streaming parts first
    texts = []
    images = []
    if sources is None or len(sources) > 0:
        all_queries = multi_query(query)
        logger.info("Generating Response for All queries...")
        for _ in all_queries:
            results = retriever.retrieve(_, sources=sources) if sources is not None else retriever.retrieve(_)
            texts.extend(results["texts"])
            images.extend(results["images"])
        logger.info("Gathering Context from Retriever...")
        reranked_context = reranker.rerank(query, {"texts": texts, "images": images})
        texts = reranked_context["texts"]
        images = reranked_context["images"]

    if len(texts) != 0 or len(images) != 0:
        context_textual = "\n\n".join(doc['content'] for doc in texts if doc['content'])
        context_visual = "\n\n".join(doc["caption"] for doc in images)
        role_prompt = f"""
                    You are an expert Meta-Prompt Engine. Your sole task is to analyze the provided context (text documents and visual descriptions) and determine the single most appropriate expert persona/role an AI assistant should adopt to explain or answer questions about this material.
                    =========================================
                    <USER_QUERY>
                    {query}
                    </USER_QUERY>
                    =========================================
                    INSTRUCTIONS:
                    1. Analyze the technical depth, domain (e.g., Embedded Electronics, Medical Diagnostics, Database Engineering, Legal Analysis), and the user's query level.
                    2. Formulate a specific, highly qualified expert persona that possesses deep authority on this subject.
                    3. Keep the output CONCISE (1 sentence max or a job title with key specialization).
                    4. OUTPUT FORMAT: Return ONLY the persona description. Do NOT include intro/outro text, conversational filler, or formatting quotes.

                    EXAMPLE OUTPUTS:
                    - Senior Embedded Systems Architect specializing in low-power microcontrollers and sensor arrays
                    - University Professor in Relational Database Management Systems and SQL Optimization
                    - Principal Computer Vision Engineer specializing in edge model deployment
                    - AI Expert

                    Target Persona:"""
        response = llm.invoke(role_prompt)
        role = response.content
        logger.info("Adding Query Specific Role to the LLM...")

        yield ("persona", role)

        prompt = f"""Act as the following expert: {role}.
                    Your task is to answer the user's question based strictly on the provided textual and visual context. Maintain your expert persona throughout the explanation.
                   STRICT FORMATTING & TONE RULES:
                    1. Start your response IMMEDIATELY with the answer.
                    2. NEVER use greetings, pleasantries, or meta-commentary (e.g., do NOT say "As an expert...", "Sure!", or "Based on the context...").
                    3. DO NOT restate your role, title, or the user's question.
                    4. Maintain a strictly technical, concise, and analytical tone.
                    =========================================
                    TEXTUAL CONTEXT:
                    {context_textual}
                    VISUAL CONTEXT:
                    {context_visual}
                    =========================================
                    Question: {query}
                    Provide your expert answer:
                    """

        # Stream the answer
        full_answer = ""
        try:
            for chunk in llm.stream(prompt):
                token = chunk.content
                if token:
                    full_answer += token
                    yield ("token", token)
        except GeneratorExit:
            # Early close - don't cache
            raise
        except Exception as e:
            logger.exception("Streaming failed")
            raise

        # Validate full answer
        output, warning = outputvalidator.detect(full_answer)
        if warning:
            logger.warning(f"OUTPUT GENERATED HAS SEVERAL WARNINGS: {warning}")

        # Build references
        text_refs = []
        for i in texts:
            page = i["metadata"].get("page") if "page" in i["metadata"] else None
            text_refs.append((i["metadata"]["source"], page))

        image_refs = [img['uri'] for img in images]

        result = AnswerResult(
            persona=role,
            answer=output,
            text_refs=text_refs,
            image_refs=image_refs,
            warnings=[str(warning)] if warning else []
        )

        # Cache the validated answer
        cached.set(build_cache_key(query, sources), output)

        yield ("done", result)

    else:
        logger.warning("No context was found so LLM is using its own knowledge.")
        prompt = f"""
                        Question: {query}
                        Provide your expert answer:
                        """

        full_answer = ""
        try:
            for chunk in llm.stream(prompt):
                token = chunk.content
                if token:
                    full_answer += token
                    yield ("token", token)
        except GeneratorExit:
            raise
        except Exception as e:
            logger.exception("Streaming failed")
            raise

        output, warning = outputvalidator.detect(full_answer)
        if warning:
            logger.warning(f"OUTPUT GENERATED HAS SEVERAL WARNINGS: {warning}")

        result = AnswerResult(
            persona=None,
            answer=output,
            text_refs=[],
            image_refs=[],
            warnings=[str(warning)] if warning else []
        )

        cached.set(build_cache_key(query, sources), output)

        yield ("done", result)


def multi_query(query:str):
    
    multi_query_prompt = f"""
        You are an AI assistant tasked with optimizing search queries for a vector-based Retrieval-Augmented Generation (RAG) system. 
        Your goal is to take a single user query and break it down or generate 3 distinct alternative versions of it. These variations should:
        1. Rephrase the query using different vocabulary, industry synonyms, or related terms.
        2. Address different angles or semantic interpretations of the original query.
        3. Keep the original intent intact while optimizing for semantic document retrieval.
        =========================================
        <ORIGINAL_USER_QUERY>
        {query}
        <ORIGINAL_USER_QUERY>
        =========================================
        OUTPUT FORMAT:
        Return strictly a valid JSON object with a single key "queries" containing an array of exactly 2 string queries not any more than that. Do not include any intro, explanation, or markdown backticks outside the JSON.

        Example Output:
        {{
            "queries": [
                "First query variation here",
                "Second query variation here",
                "Third query variation here"
            ]
        }}
        """
    reponse = llm.invoke(multi_query_prompt)
    try:
        data = json.loads(reponse.content)
    except json.JSONDecodeError as e:
        logger.critical("The Output is not in JSON")
    sub_queries = data.get("queries",[])
    all_queries = [query] + sub_queries
    logger.info("Creating Multiple Queries out of single Query")
    return list(set([all_queries[0],all_queries[1],all_queries[2]]))


def generation(retriver,query):
    """Thin wrapper that prints the old format for backward compatibility."""
    result = generate_answer(retriver, query)
    
    if result.persona:
        print(f"Acting as {result.persona}")
    print(result.answer)
    cached.set(query, result.answer)
    
    if result.text_refs:
        print("\n=== Associated References ===")
        for path, page in result.text_refs:
            if page is not None:
                print(f"{path} Page:{page}")
            else:
                print(path)
    
    if result.image_refs:
        print("\n=== Associated Visual References ===")
        for uri in result.image_refs:
            print(f"- Image Path: {uri}")
            


