# Issue BOT-02: Geração e Validação de Roteiros

## Descrição
Implementar o serviço de geração e validação de roteiros utilizando a API do Gemini, com suporte a prompts otimizados para Shorts e retentativas automáticas para falhas temporárias.

## Escopo Técnico
- **Script Service:** `services/script_service.py`.
- **Resiliência:** Mecanismo de retentativa em caso de instabilidade da API do Gemini.
- **Validação:** Verificação estrutural do roteiro gerado antes de prosseguir para o TTS.

## Critérios de Aceite
- [ ] Geração confiável de roteiros engajantes para vídeos curtos.
- [ ] Retentativas automáticas implementadas para erros temporários de rede/API.
- [ ] Validação rigorosa do formato de saída do roteiro.
