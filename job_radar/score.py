"""Nota de aderência 0–100 ao perfil DevOps/Cloud Jr 100% remoto. Explica cada ponto em `motivos`."""
import re
import unicodedata

from .models import Job

GOLPE = [
    # Telegram/WhatsApp só contam com verbo de contato (a empresa WhatsApp/Telegram não é golpe)
    r"\b(contact|message|chat|text|dm|reach|apply|send|fale|chame|chama|contato|envie|mande|candidate-se)\b"
    r".{0,40}\b(telegram|whatsapp)\b",
    r"\b(via|pelo|pela|no|on|by) (telegram|whatsapp)\b", r"registration fee",
    r"\bpay (a|the)\b.*\bfee\b", r"taxa de (inscri|cadastro)",
    r"pague (a|uma) taxa", r"\busdt\b", r"\bcrypto(currency)? (only|payment)", r"payment in .*crypto",
    r"treinamento pago", r"paid training", r"send (us )?your (bank|card)",
]
REMOTO = r"\b(remote|remoto|home ?office|anywhere|fully distributed)\b"
NAO_REMOTO = r"\b(on-?site|onsite|presencial|in-office|hybrid|h[ií]brido)\b"
MUNDO = (r"\b(worldwide|anywhere|global|latam|latin america|south america|americas|brazil|brasil|são paulo|sp|rj|mg"
         r"|minas gerais|rio de janeiro|paraná|santa catarina|rio grande do sul)\b")
SO_REGIAO = (r"\b(us|usa|u\.s\.|united states|eu|europe|uk|canada)[ -]?(only|based|residents?)\b"
             r"|\bmust (be|reside) in the (us|eu|uk)\b|\bonly (us|eu|uk)\b")
FORA_LATAM = (r"\b(us|usa|u\.s\.|united states|europe|eu|uk|united kingdom|emea|apac|asia|canada|toronto|"
              r"germany|india|australia|new york|london|berlin)\b")
JUNIOR = r"\b(junior|jr\.?|j[uú]nior|entry[- ]level|associate|graduate|trainee|0-2 years|1-2 years)\b"
SENIOR = r"\b(senior|sr\.?|s[eê]nior|lead|staff|principal|head of|[5-9]\+? years|1\d\+? years)\b"
CONTRATO = r"\b(contractor|contract|pj|b2b|freelance|freelancer|independent contractor)\b"
INGLES_FORTE = r"\b(native|fluent|c1|c2|bilingual)\b.{0,20}\benglish\b|\benglish\b.{0,20}\b(native|fluent)\b"


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").lower()


def is_scam(texto: str) -> bool:
    t = _norm(texto)
    return any(re.search(p, t) for p in GOLPE)


def score(job: Job, cfg: dict) -> tuple[int, list[str]]:
    t = _norm(" ".join([job.title, job.location, job.company, job.text]))
    if is_scam(t):
        return 0, ["golpe: pede taxa, Telegram/WhatsApp ou cripto — descartada"]

    pesos = cfg["nota"]["pesos"]
    motivos: list[str] = []
    total = 0
    so_regiao = False

    # remoto — o campo "local" manda; o texto todo só vale quando não há local
    p = pesos["remoto"]
    loc = _norm(job.location)
    if loc:
        mundo = re.search(MUNDO, loc) and not re.search(r"\bglobal\b", loc) or "worldwide" in loc or "anywhere" in loc
        neutro = re.fullmatch(r"\s*(100% )?(remote|remoto|anywhere)\s*", loc)
        # local com cidade/país/região que não é Brasil/LATAM/worldwide = restrito
        restrito = not mundo and not neutro
    else:
        mundo = re.search(MUNDO, t)
        restrito = re.search(SO_REGIAO, t) and not mundo
    remoto = re.search(REMOTO, t)
    if re.search(NAO_REMOTO, t) and not remoto:
        pts, m = 0, "remoto: não (presencial/híbrido)"
    elif remoto and restrito:
        pts, m = round(p / 6), "remoto: só EUA/UE/UK, sem worldwide"
        so_regiao = True
    elif remoto and mundo:
        pts, m = p, "remoto: aceita Brasil/LATAM/worldwide"
    elif remoto:
        pts, m = round(p * 2 / 3), "remoto: sem região informada"
    elif re.search(r"\b(latam|latin america|americas)\b", t):
        pts, m = round(p / 3), "remoto: não informado, vaga LATAM/Brasil"
    else:
        pts, m = 0, "remoto: não informado"
    total += pts
    motivos.append(f"{m} (+{pts})")

    # nível
    p = pesos["nivel"]
    titulo = _norm(job.title)
    if re.search(SENIOR, titulo) or (re.search(SENIOR, t) and not re.search(JUNIOR, t)):
        pts, m = 0, "nível: sênior/lead"
    elif re.search(JUNIOR, titulo) or re.search(JUNIOR, t):
        pts, m = p, "nível: júnior/entry"
    else:
        pts, m = p // 2, "nível: não informado"
    total += pts
    motivos.append(f"{m} (+{pts})")

    # stack
    st = cfg["nota"]["stack"]
    achou = [w for w in st["palavras"] if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t)]
    if not achou and len(job.text) < 200:
        # alerta de e-mail traz só título/empresa/local: sem descrição, não dá para avaliar a stack
        pts = pesos["stack"] // 2
        motivos.append(f"stack: descrição curta, não avaliada (+{pts})")
    else:
        pts = min(pesos["stack"], len(achou) * st["por_palavra"])
        motivos.append(f"stack: {', '.join(achou) or 'nenhuma'} (+{pts})")
    total += pts

    # contrato
    curto = len(job.text) < 200  # alerta de e-mail: só título/empresa/local
    if re.search(CONTRATO, t):
        pts, m = pesos["contrato"], "PJ/contractor"
    elif curto:
        pts, m = pesos["contrato"] // 2, "não avaliado (alerta curto)"
    else:
        pts, m = 0, "não informado"
    total += pts
    motivos.append(f"contrato: {m} (+{pts})")

    # inglês
    pts = pesos["ingles"] // 2 if re.search(INGLES_FORTE, t) else pesos["ingles"]
    total += pts
    motivos.append(f"inglês: {'fluente/nativo exigido' if pts < pesos['ingles'] else 'ok'} (+{pts})")

    cargo = cfg["nota"].get("cargo", {})
    if cargo.get("palavras"):
        titulo = _norm(job.title)
        if not any(re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", titulo) for w in cargo["palavras"]):
            teto = cfg["nota"].get("teto_fora_da_area", 30)
            if total > teto:
                motivos.append(f"cargo fora da área (título) → máx. {teto}")
                total = teto
    if so_regiao:  # decisão 07/12: vaga só EUA/UE sem "worldwide" → nota baixa (teto)
        teto = cfg["nota"].get("teto_so_regiao", 40)
        if total > teto:
            motivos.append(f"teto: só EUA/UE/UK → máx. {teto}")
            total = teto
    return max(0, min(100, total)), motivos
