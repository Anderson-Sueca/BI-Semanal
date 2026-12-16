from __future__ import annotations

from pathlib import Path


_shared_services = Path(__file__).resolve().parents[3] / "Painel Carteira de Clientes" / "app" / "services"
if _shared_services.exists() and str(_shared_services) not in __path__:
    __path__.append(str(_shared_services))
