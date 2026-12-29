# Schema Contract Lab

Projeto de estudo desenvolvido com assistência de IA.

Base didática de estudo. Não é entrega profissional nem prova de autoria ou experiência do estudante. Todos os eventos são fictícios; não utiliza credenciais, rede ou dados de terceiros.

**Problema:** antes de migrar um consumidor de dados, provar que novos contratos ainda aceitam os eventos de versões antigas e não descartam propriedades. A CLI avalia mudanças entre versões adjacentes, valida cada evento na versão original e, se for compatível, valida também no destino. Em caso de violação, bloqueia o lote inteiro; não corrige dados silenciosamente.

## Executar (Python 3.12; apenas biblioteca padrão)

```sh
python contract.py contracts.json events.json
python -m unittest -v
```

No Windows pode ser necessário trocar `python` por `py`. Rodar a partir da pasta extraída. O exemplo retorna PASS, 4 eventos de entrada, 3 IDs únicos, 1 duplicata semântica (ordem dos campos não importa). Os 3 registros de replay são ordenados por ID e identificam versão de origem e destino. A saída contém SHA-256 do contrato e da representação canônica dos dados de replay. Código de saída: 0 PASS, 2 BLOCK (mudança incompatível, evento inválido ou IDs conflitantes), 1 ERROR (arquivo/estrutura inválida). Não grava estado nem aplica migração.

## Contrato e arquitetura

* Cada contrato tem campos com tipo exato (integer, boolean ou string), required e nullable. Campo ausente não equivale a null. Booleano não é inteiro, mesmo que Python aceite uma relação entre eles.
* V1 → V2 é compatível para leitura dos eventos históricos se só acrescentar campos opcionais, flexibilizar required/nullable, ou não mudar nada. Remoção, troca de tipo, aperto de required/nullable e novo campo obrigatório bloqueiam, mesmo sem eventos. Não promete compatibilidade no sentido inverso.
* Arquivo: até 128 KiB, chaves JSON repetidas e constantes não JSON são erros. O validador exige objeto sem campos não declarados. Versões consecutivas e IDs não vazios.
* Replay de dados históricos preserva o payload: ausentes opcionais ficam ausentes e null explícito continua null. A assinatura canônica identifica duplicatas de eventos inteiros (incluindo versão); mesmo ID, versão ou payload diferente gera conflito. A ordenação torna a saída de sucesso independente da ordem de chegada; em caso de bloqueio não há replay parcial.
* O relatório fornece evidência reproduzível, não é assinatura digital nem prova de autenticidade da fonte. Não implementa JSON Schema geral, conversões, registry/streaming, banco, migração real, contratos distribuídos, política de privacidade ou persistência de IDs entre lotes. Não simula comportamento de sistemas reais.

## Seu estudo (45–90 minutos)

1. Execute a CLI, explique a diferença entre compatibilidade retroativa e futura e localize os dois hashes.
2. Acrescente V3 com campo opcional. Reordene eventos e prove com um novo teste que o hash do replay se mantém para uma mesma cadeia de contratos.
3. Proponha tipo enum com lista não vazia; adicione validação, rejeição da contração e teste de ampliação compatível. Comece por teste que falha.
4. Implemente um modo de migração explícita para renomear um campo sem perdê-lo (não aceite remoção silenciosa), com teste de reversibilidade e colisão.
5. Revise as duplicatas conflituosas e explique como manter deduplicação entre lotes com SQLite e uma chave única, sem afirmar garantia distribuída.

Registre quais partes você realmente alterou, logs de testes e limites. Faça commits reais ao desenvolver; não atribua a si o código-base assistido.
