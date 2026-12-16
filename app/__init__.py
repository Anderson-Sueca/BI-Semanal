from __future__ import annotations

from pathlib import Path


# O BI Semanal é um aplicativo independente, mas compartilha a camada de
# dados da Carteira de Clientes. Assim, as credenciais continuam centralizadas
# no .env da Carteira e não são duplicadas neste módulo.
_shared_app = Path(__file__).resolve().parents[2] / "Painel Carteira de Clientes" / "app"
if _shared_app.exists() and str(_shared_app) not in __path__:
    __path__.append(str(_shared_app))
