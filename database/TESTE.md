# Teste de login e clientes

No Windows, feche a instância anterior com PARAR_SOFTWARE.bat. Em uma instalação nova, execute INSTALAR_SOFTWARE.bat. Com o Docker Desktop em execução (contêineres Linux), abra INICIAR_TESTE_BANCO.bat. Na primeira execução o Docker baixa o PostgreSQL 16. O volume dados preserva os cadastros ao reiniciar.

Entre com adm1 para Fenster ou adm2 para Menster usando as senhas de teste combinadas. Em Cadastro de Cliente, preencha os dados e clique em Salvar cliente. Abra outra janela privada e entre como a outra empresa. A carteira deve estar vazia no primeiro acesso. As duas empresas podem salvar o mesmo CPF/CNPJ. Use Sair para trocar a conta.

A carteira fica no PostgreSQL da API. Para comparar sessões, use dois perfis de navegador apontando para a mesma aplicação. Para compartilhar entre computadores, ambos precisam usar a mesma API e o mesmo banco. O iniciador local escuta na interface de loopback.

Para um PostgreSQL existente (13 ou superior), defina DATABASE_URL no ambiente da API, instale api/requirements.txt e execute python database/setup.py. Em uma base dedicada a testes, acrescente --demo para provisionar as duas contas. O esquema e a migração são aplicados em uma transação. As senhas de teste têm verificadores Argon2id. A opção --demo destina-se exclusivamente a uma base de testes.

O cadastro anterior guardava um rascunho por navegador. Ao abrir a conta de teste adm1 da Fenster, o sistema recupera o rascunho legado daquele navegador. Use Salvar cliente para incluí-lo na carteira. Os novos rascunhos e metadados locais da OP têm chave por empresa. O armazenamento de orçamentos, modelos, marcas e preços por empresa integra as fases seguintes.
