import os
from dotenv import load_dotenv

load_dotenv()

def ask_gemini(question: str, dashboard_context: dict) -> str:
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY belum diatur. Buat file .env di folder project dan isi GEMINI_API_KEY=API_KEY_ANDA.")
    try:
        from google import genai
    except ImportError as exc:
        raise RuntimeError("Library google-genai belum terpasang. Jalankan: pip install -r requirements.txt") from exc

    client = genai.Client(api_key=api_key)
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    prompt = f"""You are Sales Volume Intelligence Assistant for Bank Mega.\n\nAnswer in clear, concise Indonesian suitable for business users and BOD. Use only the dashboard context below for numerical claims. If a requested detail is not present, say that it is not available in the current context; do not invent figures. Explain calculations when useful.\n\nDASHBOARD CONTEXT:\n{dashboard_context}\n\nUSER QUESTION:\n{question}\n"""
    try:
        response = client.models.generate_content(model=model, contents=prompt)
        text = getattr(response, "text", None)
        if not text:
            raise RuntimeError("Gemini tidak mengembalikan jawaban. Coba ulangi pertanyaannya.")
        return text.strip()
    except Exception as exc:
        raise RuntimeError(f"Gemini API gagal: {exc}") from exc
