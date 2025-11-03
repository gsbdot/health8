import pytest
from playwright.sync_api import Page, expect
import uuid

# Define a URL base para os testes
BASE_URL = "http://127.0.0.1:5000"

def test_referrals_page_loads_for_health_professional(page: Page):
    """
    Testa se a página de encaminhamentos pendentes carrega corretamente
    para um usuário com o papel de PROFISSIONAL_SAUDE.
    """
    
    # --- Parte 1: Login como Gestor para criar o Profissional de Saúde ---
    page.goto(f"{BASE_URL}/auth/login")
    page.fill("input[name='subdominio']", "default")
    page.fill("input[name='email']", "gestor@default.com")
    page.fill("input[name='password']", "admin")
    page.click("button[type='submit']")

    # --- CORREÇÃO AQUI ---
    page.wait_for_url(f"{BASE_URL}/gestor/dashboard")
    expect(page).to_have_url(f"{BASE_URL}/gestor/dashboard")

    # Navegar para a criação de um novo usuário
    page.click("a:has-text('Novo Usuário')")
    page.wait_for_url(f"{BASE_URL}/gestor/usuarios/novo")
    expect(page).to_have_url(f"{BASE_URL}/gestor/usuarios/novo")

    # Criar um novo usuário do tipo PROFISSIONAL_SAUDE
    professional_email = f"professional-{str(uuid.uuid4())[:8]}@plataforma.com"
    
    page.fill("input[name='nome_completo']", "Dr. Profissional Teste")
    page.fill("input[name='email']", professional_email)
    page.select_option("select[name='role']", "PROFISSIONAL_SAUDE")
    page.fill("input[name='password']", "senha123")
    page.click("button[type='submit']")

    page.wait_for_url(f"{BASE_URL}/gestor/dashboard")
    expect(page).to_have_url(f"{BASE_URL}/gestor/dashboard")

    # --- Parte 2: Logout do Gestor ---
    page.click("a:has-text('Logout')")
    page.wait_for_url(f"{BASE_URL}/auth/login")
    expect(page).to_have_url(f"{BASE_URL}/auth/login")

    # --- Parte 3: Login como o Novo Profissional e Verificação ---
    page.fill("input[name='subdominio']", "default")
    page.fill("input[name='email']", professional_email)
    page.fill("input[name='password']", "senha123")
    page.click("button[type='submit']")

    # 1. Verifica se o dashboard do profissional carregou
    page.wait_for_url(f"{BASE_URL}/gestor/dashboard")
    expect(page).to_have_url(f"{BASE_URL}/gestor/dashboard") # Profissional e Gestor usam o mesmo dashboard
    expect(page.locator("h4:has-text('Fila Acolhimento')")).to_be_visible()

    # 2. Verifica se a página de Encaminhamentos Pendentes carrega
    page.click("a:has-text('Encaminhamentos Pendentes')")
    page.wait_for_url(f"{BASE_URL}/gestor/encaminhamentos")
    expect(page).to_have_url(f"{BASE_URL}/gestor/encaminhamentos")
    expect(page.locator("h3:has-text('Encaminhamentos Pendentes')")).to_be_visible()