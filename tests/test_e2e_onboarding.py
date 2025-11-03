import pytest
from playwright.sync_api import Page, expect
import uuid

# Define a URL base para os testes
BASE_URL = "http://127.0.0.1:5000"

def test_turnkey_onboarding_flow(page: Page):
    """
    Testa o fluxo completo de onboarding de uma nova prefeitura,
    desde a criação pelo Super Admin até a verificação do dashboard do novo gestor.
    """
    
    # --- Parte 1: Login como Super Admin e Criação da Prefeitura ---
    page.goto(f"{BASE_URL}/super-admin/login")
    page.fill("input[name='email']", "superadmin@plataforma.com")
    page.fill("input[name='password']", "superadmin")
    page.click("button[type='submit']")

    # --- CORREÇÃO AQUI ---
    # Espera explicitamente o redirecionamento para o dashboard
    page.wait_for_url(f"{BASE_URL}/super-admin/dashboard")
    expect(page).to_have_url(f"{BASE_URL}/super-admin/dashboard")
    
    page.click("a:has-text('Nova Prefeitura')")

    page.wait_for_url(f"{BASE_URL}/super-admin/prefeituras/nova")
    expect(page).to_have_url(f"{BASE_URL}/super-admin/prefeituras/nova")

    # Gerar um nome de subdomínio único para o teste
    subdominio = f"teste-onboarding-{str(uuid.uuid4())[:8]}"
    
    page.fill("input[name='nome_cidade']", f"Cidade de Teste {subdominio}")
    page.fill("input[name='subdominio']", subdominio)
    page.click("button[type='submit']")

    page.wait_for_url(f"{BASE_URL}/super-admin/dashboard")
    expect(page).to_have_url(f"{BASE_URL}/super-admin/dashboard")
    
    # --- Parte 2: Criação do Primeiro Gestor ---
    # Encontra a prefeitura recém-criada na tabela e clica em "Criar 1º Gestor"
    page.click(f"tr:has-text('{subdominio}') >> a:has-text('Criar 1º Gestor')")
    
    # --- CORREÇÃO AQUI (LINHA 45) ---
    # O ID não é mais fixo '2'. Usamos um curinga '*' para aceitar qualquer ID.
    page.wait_for_url(f"{BASE_URL}/super-admin/prefeituras/*/criar-gestor")
    
    # Verificação opcional para garantir que estamos na página certa
    expect(page.locator("h3")).to_have_text("Criar Primeiro Gestor")

    gestor_email = f"gestor-{subdominio}@teste.com"
    page.fill("input[name='nome_completo']", "Gestor de Teste")
    page.fill("input[name='email']", gestor_email)
    page.fill("input[name='password']", "senha123")
    page.click("button[type='submit']")

    page.wait_for_url(f"{BASE_URL}/super-admin/dashboard")
    expect(page).to_have_url(f"{BASE_URL}/super-admin/dashboard")

    # --- Parte 3: Logout do Super Admin ---
    page.click("a:has-text('Logout')")
    page.wait_for_url(f"{BASE_URL}/super-admin/login")
    expect(page).to_have_url(f"{BASE_URL}/super-admin/login")

    # --- Parte 4: Login como o Novo Gestor e Verificação ---
    page.goto(f"{BASE_URL}/auth/login")
    
    page.fill("input[name='subdominio']", subdominio)
    page.fill("input[name='email']", gestor_email)
    page.fill("input[name='password']", "senha123")
    page.click("button[type='submit']")

    # 1. Verifica se o dashboard do gestor carregou
    page.wait_for_url(f"{BASE_URL}/gestor/dashboard")
    expect(page).to_have_url(f"{BASE_URL}/gestor/dashboard")
    expect(page.locator("h2")).to_have_text("Painel de Governança")

    # 2. Verifica se o onboarding do chatbot funcionou
    page.click("a:has-text('Editor do Chatbot')")
    page.wait_for_url(f"{BASE_URL}/gestor/chatbot/editor")
    expect(page).to_have_url(f"{BASE_URL}/gestor/chatbot/editor")
    
    # Verifica se o nó inicial padrão (criado pelo onboarding) está visível
    expect(page.locator("div.drawflow-node:has-text('Olá! Sou a assistente virtual')")).to_be_visible()