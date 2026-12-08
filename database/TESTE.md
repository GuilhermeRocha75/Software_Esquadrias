# Teste de login e clientes

No Windows, instale o servidor nativo pelo PowerShell com winget install --exact --id PostgreSQL.PostgreSQL.16 --interactive. No assistente, instale PostgreSQL Server, escolha uma senha para postgres e mantenha a porta 5432. Se usar outra porta, defina ESQUADRIAS_PG_PORT. Em uma instalação nova do software, execute INSTALAR_SOFTWARE.bat. Feche uma instância anterior com PARAR_SOFTWARE.bat e abra INICIAR_SOFTWARE.bat. Na primeira configuração, informe a senha do postgres. O iniciador cria o usuário da aplicação e o banco esquadrias_demo. A credencial da aplicação fica protegida pelo Windows no perfil do usuário. A migração de cadastros de um volume Docker anterior exige backup e restauração.

Entre com adm1 para Fenster ou adm2 para Menster usando as senhas de teste combinadas. Em Cadastro de Cliente, preencha os dados e clique em Salvar cliente. Abra outra janela privada e entre como a outra empresa. A carteira deve estar vazia no primeiro acesso. As duas empresas podem salvar o mesmo CPF/CNPJ. Use Sair para trocar a conta.

A carteira fica no PostgreSQL da API. Para comparar sessões, use dois perfis de navegador apontando para a mesma aplicação. Para compartilhar entre computadores, ambos precisam usar a mesma API e o mesmo banco. O iniciador local escuta na interface de loopback.

Para um PostgreSQL existente (13 ou superior), defina DATABASE_URL no ambiente da API, instale api/requirements.txt e execute python database/setup.py. Em uma base dedicada a testes, acrescente --demo para provisionar as duas contas. O esquema e a migração são aplicados em uma transação. As senhas de teste têm verificadores Argon2id. A opção --demo destina-se exclusivamente a uma base de testes.

O cadastro anterior guardava um rascunho por navegador. Ao abrir a conta de teste adm1 da Fenster, o sistema recupera o rascunho legado daquele navegador. Use Salvar cliente para incluí-lo na carteira. Os novos rascunhos e metadados locais da OP têm chave por empresa. O armazenamento de orçamentos, modelos, marcas e preços por empresa integra as fases seguintes.
