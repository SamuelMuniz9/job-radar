from job_radar.models import Job
from job_radar.score import is_scam, score


def job(title, text="", location=""):
    return Job(source="teste", title=title, url="https://exemplo.com/1", text=text, location=location)


def test_vaga_ideal_passa_do_minimo(cfg):
    j = job("[Hiring] Junior DevOps Engineer (Remote, Worldwide)",
            "Contractor role. AWS, Docker, Linux, Terraform, GitHub Actions, Kubernetes.")
    nota, motivos = score(j, cfg)
    assert nota >= cfg["nota"]["minimo"]
    assert any("remoto" in m for m in motivos)


def test_senior_presencial_fica_baixo(cfg):
    j = job("[Hiring] Senior SRE - onsite in Berlin", "AWS, Kubernetes, 8+ years")
    nota, _ = score(j, cfg)
    assert nota < cfg["nota"]["minimo"]


def test_remoto_so_eua_sem_worldwide_tem_nota_baixa_de_remoto(cfg):
    so_eua = job("[Hiring] Junior DevOps (Remote - US only)", "AWS Docker Linux Terraform Kubernetes contractor")
    mundo = job("[Hiring] Junior DevOps (Remote - worldwide)", "AWS Docker Linux Terraform Kubernetes contractor")
    assert score(so_eua, cfg)[0] < score(mundo, cfg)[0]
    assert score(so_eua, cfg)[0] < cfg["nota"]["minimo"]


def test_eu_only_tambem_cai(cfg):
    j = job("[Hiring] Junior Cloud Engineer, Remote (EU only)", "AWS Docker Linux Terraform contractor")
    assert score(j, cfg)[0] < cfg["nota"]["minimo"]


def test_latam_e_brasil_contam_como_remoto_ok(cfg):
    j = job("Engenheiro DevOps Júnior — remoto (Brasil), PJ", "AWS, Docker, Linux, Terraform, CI/CD")
    assert score(j, cfg)[0] >= cfg["nota"]["minimo"]


def test_stack_tem_teto_no_peso(cfg):
    texto = " ".join(cfg["nota"]["stack"]["palavras"])
    _, motivos = score(job("DevOps", texto), cfg)
    stack = [m for m in motivos if m.startswith("stack")][0]
    assert f"+{cfg['nota']['pesos']['stack']}" in stack


def test_ingles_fluente_exigido_perde_pontos(cfg):
    base = "Junior DevOps remote worldwide contractor AWS Docker Linux Terraform"
    t = "Junior DevOps"
    assert score(job(t, base + " native English required"), cfg)[0] < score(job(t, base), cfg)[0]


def test_nota_fica_entre_0_e_100(cfg):
    texto = " ".join(cfg["nota"]["stack"]["palavras"]) + " junior remote worldwide contractor"
    nota, _ = score(job("x", texto), cfg)
    assert 0 <= nota <= 100


def test_golpe_zera_a_nota(cfg):
    j = job("[Hiring] Junior DevOps remote worldwide",
            "AWS Docker. Contact me on Telegram, pay a small registration fee to start")
    nota, motivos = score(j, cfg)
    assert nota == 0
    assert motivos[0].startswith("golpe")


def test_is_scam_detecta_sinais():
    assert is_scam("Message me on telegram @fulano")
    assert is_scam("pague a taxa de inscrição")
    assert is_scam("payment in USDT crypto only")
    assert not is_scam("Remote junior DevOps, AWS and Docker, contractor")


def test_alerta_curto_sem_descricao_nao_perde_stack_inteira(cfg):
    # alertas do LinkedIn trazem só título/empresa/local: stack fica "não avaliada" (metade), não zero
    j = Job(source="gmail:linkedin", title="Junior DevOps Engineer", company="Acme", location="Brasil (Remoto)",
            url="https://www.linkedin.com/jobs/view/1/", text="Junior DevOps Engineer Acme Brasil (Remoto)")
    nota, motivos = score(j, cfg)
    assert nota >= cfg["nota"]["minimo"]
    assert any("não avaliada" in m for m in motivos)


def alerta(title, location, company="Empresa"):
    return Job(source="gmail:linkedin", title=title, company=company, location=location,
               url="https://www.linkedin.com/jobs/view/1/", text=f"{title} {company} {location}")


def test_cargo_fora_da_area_tem_teto_mesmo_remoto_e_pj(cfg):
    nota, motivos = score(alerta("Appointment Setter - PJ - Remoto", "Brasil"), cfg)
    assert nota <= cfg["nota"]["teto_fora_da_area"]
    assert any("fora da área" in m for m in motivos)


def test_devops_remoto_com_local_no_brasil_entra_na_fila(cfg):
    assert score(alerta("DevOps - Remote Work", "São Paulo, SP"), cfg)[0] >= cfg["nota"]["minimo"]


def test_sdet_junior_remoto_entra_na_fila(cfg):
    assert score(alerta("SDET (Junior/Mid) - Remote Work", "Minas Gerais, Brasil"), cfg)[0] >= cfg["nota"]["minimo"]


def test_latam_sem_dizer_remoto_ganha_parcial(cfg):
    _, motivos = score(alerta("DevOps Engineer | LATAM", "Brasil"), cfg)
    assert any("LATAM/Brasil" in m and "(+10)" in m for m in motivos)


def test_whatsapp_ou_telegram_como_empresa_nao_e_golpe():
    assert not is_scam("Product Manager, WhatsApp - Brazil WhatsApp São Paulo, SP")
    assert not is_scam("Backend Engineer Telegram Dubai")
    assert is_scam("Envie seu currículo pelo WhatsApp (11) 9xxxx")
    assert is_scam("apply via telegram")


def api(title, location, text):
    return Job(source="remoteok", title=title, company="X", location=location, url="https://x.com/1",
               text="remote devops " + text + " " + "x" * 300)


def test_local_us_only_manda_mesmo_com_global_na_descricao(cfg):
    j = api("Core Systems Automation Engineer", "US Only",
            "We are a global company. Automation, Linux, AWS, Python, Bash, CI/CD, junior friendly team")
    assert score(j, cfg)[0] <= cfg["nota"]["teto_so_regiao"]


def test_local_europa_ou_cidade_fora_da_latam_e_restrito(cfg):
    for loc in ("Europe", "Toronto", "UK", "EMEA", "Asia"):
        j = api("DevOps Engineer", loc, "global team, AWS, Docker, Linux, Terraform, Kubernetes, contractor")
        assert score(j, cfg)[0] < cfg["nota"]["minimo"], loc


def test_local_worldwide_ou_latam_continua_ok(cfg):
    for loc in ("Worldwide", "Latin America (LATAM)", "Americas, LATAM, Canada, USA timezones", "Brazil"):
        j = api("Junior DevOps Engineer", loc, "AWS, Docker, Linux, Terraform, contractor")
        assert score(j, cfg)[0] >= cfg["nota"]["minimo"], loc


def test_titulo_senior_manda_no_nivel(cfg):
    j = api("Senior SRE, Site Experience", "Worldwide", "you will mentor junior engineers. AWS Linux Kubernetes")
    _, motivos = score(j, cfg)
    assert any(m.startswith("nível: sênior") for m in motivos)


def test_cidade_qualquer_fora_da_latam_e_restrita_e_so_remote_e_neutro(cfg):
    assert score(api("DevOps Engineer", "Boston", "AWS Docker Linux Terraform contractor"), cfg)[0] < 50
    _, motivos = score(api("DevOps Engineer", "Remote", "AWS Docker Linux"), cfg)
    assert any("sem região informada" in m for m in motivos)
