# Como contribuir

1. Crie uma branch a partir da `main` (`git switch -c nome-da-mudanca`).
2. Faça a mudança e envie a branch (`git push -u origin nome-da-mudanca`).
3. Abra um pull request para a `main`. O CI roda sozinho: `python` (sintaxe dos scripts) e `pagina` (a página abre e os controles de cada instrumento respondem sem erro).
4. Mescle só com o CI verde.

A `main` deve ficar sempre funcionando. Evite enviar direto para ela.
