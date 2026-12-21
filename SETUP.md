# Setup (passo a passo)

> Este arquivo é só para você. Pode apagá-lo depois de configurar tudo.

## 1. Criar o repositório
Crie um repositório **público** chamado exatamente `vyszraelhanna` (igual ao seu username) no GitHub.

## 2. Enviar os arquivos
```bash
cd vyszraelhanna
git init -b main
git add .
git commit -m "Initial commit"
git remote add origin https://github.com/vyszraelhanna/vyszraelhanna.git
git push -u origin main
```

## 3. Criar o token
GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token:
- Repository access: **All repositories**
- Account permissions: `Followers` (read)
- Repository permissions: `Contents` (read), `Commit statuses` (read), `Metadata` (read)

## 4. Adicionar os secrets
No repositório: Settings → Secrets and variables → Actions → New repository secret
- `ACCESS_TOKEN` = o token criado
- `USER_NAME` = `vyszraelhanna`

Depois: Settings → Actions → General → Workflow permissions → **Read and write permissions**.

## 5. Rodar os workflows
Aba **Actions** → **README build** → Run workflow (atualiza Repos, Stars, Commits, Followers e Lines of Code nos SVGs; a primeira execução pode demorar vários minutos).
Depois rode **my-badges**.

## 6. Publicar o npx card
```bash
cd vyszraelhanna
npm install
npm login
npm publish
```
Se o nome `vyszraelhanna` já estiver ocupado no npm, use `"name": "@vyszraelhanna/card"` no `package.json` e publique com `npm publish --access public`.

Teste: `npx vyszraelhanna`

## Personalizar
- Os textos fixos (OS, Kernel, IDE, Languages…) ficam em `light_mode.svg` e `dark_mode.svg`.
- Uptime é texto fixo. Os campos atualizados sozinhos são: Repos, Contributed, Stars, Commits, Followers e Lines of Code.
- O workflow roda todo dia às 04:00 UTC.
