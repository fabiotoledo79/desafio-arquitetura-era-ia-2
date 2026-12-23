import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException

from . import cache, db, guard, hr, knowledge, llm, retrieval, telemetry
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health")
def health():
    return {"status": "ok"}


def lookup_cache(tenant_id: str, kb_version: str,
                 question: str) -> tuple[dict | None, str | None, list[float] | None]:
    """A resposta guardada e a origem dela, ou o embedding da pergunta para as próximas etapas."""
    cached = cache.get_exact(tenant_id, kb_version, question)
    if cached is not None:
        return cached, "exact_cache", None
    embedding = llm.embed([question])[0]
    semantic = cache.get_semantic(tenant_id, kb_version, embedding)
    if semantic is not None:
        return semantic[0], "semantic_cache", embedding
    return None, None, embedding


def answer_with_model(tenant_id: str, employee_id: str | None, question: str, embedding: list[float],
                      personal: bool) -> dict:
    employee = None
    if employee_id and personal:
        with telemetry.tracer.start_as_current_span("hr.get_employee"):
            employee = hr.get_employee(tenant_id, employee_id)
    with telemetry.tracer.start_as_current_span("retrieval.search") as span:
        found = retrieval.search(tenant_id, embedding)
        # A publicação já recusa conteúdo hostil; aqui a mesma política vale para o que entrou na base antes dela.
        chunks = [c for c in found if guard.violation(c["content"]) is None]
        span.set_attribute("app.retrieval.documents", [c["doc_id"] for c in chunks])
        span.set_attribute("app.retrieval.blocked", len(found) - len(chunks))
    answer, cited = parse_model_output(llm.chat(build_messages(tenant_id, question, chunks, employee)))

    titles = {c["doc_id"]: c["title"] for c in chunks}
    sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
               if doc_id in titles]
    return {"answer": answer, "sources": sources}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question
    # A resposta a uma pergunta pessoal só vale para quem perguntou, e só agora: não lê nem grava cache.
    personal = hr.is_personal(question)
    # Lida antes da busca: se a base mudar no meio, a resposta fica gravada sob a versão antiga, que ninguém mais lê.
    kb_version = knowledge.index_version(tenant_id)

    with telemetry.tracer.start_as_current_span("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        telemetry.capture_content(span, "app.question", question)

        with telemetry.tracer.start_as_current_span("cache.lookup") as cache_span:
            if personal:
                response, origin, embedding = None, None, llm.embed([question])[0]
                cache_span.set_attribute("app.cache.result", "bypass")
            else:
                response, origin, embedding = lookup_cache(tenant_id, kb_version, question)
                cache_span.set_attribute("app.cache.result", origin or "miss")

        if response is None:
            origin = "model"
            response = answer_with_model(tenant_id, x_employee_id, question, embedding, personal)
            if not personal:
                cache.put_exact(tenant_id, kb_version, question, response)
                cache.put_semantic(tenant_id, kb_version, question, embedding, response)

        span.set_attribute("app.origin", origin)
        telemetry.capture_content(span, "app.answer", response["answer"])
        return {**response, "origin": origin}


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    title, content = " ".join(guard.visible(body.title).split()), guard.visible(body.content)
    reason = guard.first_violation(knowledge.chunk(title, content))
    if reason:
        raise HTTPException(status_code=422, detail=f"documento recusado: {reason}")
    knowledge.upsert_document(tenant_id, body.doc_id, title, content)
    return {"doc_id": body.doc_id, "reindex": knowledge.reindex(tenant_id)}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    if not knowledge.delete_document(tenant_id, doc_id):
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": knowledge.reindex(tenant_id)}
