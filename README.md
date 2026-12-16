# BI Semanal

Aplicação independente para acompanhamento semanal de vendas, metas, orçamento, conversão e margem de contribuição.

O módulo reutiliza a camada de dados da `Painel Carteira de Clientes`: as credenciais continuam no `.env` da Carteira e as conexões são feitas pelo mesmo repositório. Nenhuma credencial é duplicada neste projeto.

## Executar

No PowerShell, a partir desta pasta:

```powershell
$env:PYTHONPATH='.'
uvicorn app.main:app --host 127.0.0.1 --port 8766
```

Abrir `http://127.0.0.1:8766`.
