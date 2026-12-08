from job_radar.forbidden import check_text, load_terms


def test_carrega_termos_ignorando_comentarios_e_vazios(tmp_path):
    f = tmp_path / "termos.txt"
    f.write_text("# empregador e clientes\nEmpresaX\n\n  ClienteY  \n")
    assert load_terms(f) == ["EmpresaX", "ClienteY"]


def test_arquivo_ausente_vira_lista_vazia(tmp_path):
    assert load_terms(tmp_path / "nao_existe.txt") == []


def test_acha_termo_sem_diferenciar_maiusculas_e_acentos():
    hits = check_text("Hoje na empresax resolvi um problema de DHCP", ["EmpresaX"])
    assert hits and hits[0]["tipo"] == "termo" and "empresax" in hits[0]["trecho"].lower()
    assert check_text("Na Ação Ltda", ["acao ltda"])


def test_barra_ip_email_e_segredo_mesmo_sem_lista():
    assert check_text("o servidor 10.0.0.15 caiu", [])[0]["tipo"] == "ip"
    assert check_text("fale com fulano@empresa.com.br", [])[0]["tipo"] == "email"
    token_falso = "ghp_" + "a" * 36  # montado em tempo de execução para não parecer segredo no código
    assert check_text(f"token: {token_falso}", [])[0]["tipo"] == "segredo"


def test_texto_limpo_passa():
    assert check_text("Aprendi GitHub Actions com cron e secrets no meu projeto pessoal.", ["EmpresaX"]) == []


def test_termo_curto_nao_casa_dentro_de_outra_palavra():
    assert check_text("Aprendi Kubernetes", ["net"]) == []
