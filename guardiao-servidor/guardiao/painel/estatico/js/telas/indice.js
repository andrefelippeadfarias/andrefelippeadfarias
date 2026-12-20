// Registro das telas, na ordem do menu. A primeira é a de partida.
//
// Como fazer uma tela (js/telas/<nome>.js):
//   export default {
//     id: 'eventos',            // vai na rota: #eventos
//     titulo: 'Eventos',        // título da tela e do menu
//     curto: 'Eventos',         // rótulo curto da barra inferior do celular (opcional)
//     icone: 'lista',           // um nome da lista fixa de dom.js
//     montar(raiz, ctx) {},     // monta tudo dentro de raiz (já vazia); ctx descrito em principal.js
//     atualizar(ctx) {},        // chamado quando o estado muda; ctx.mudou diz o quê
//                               // ('instantaneo', 'vitais', 'catalogo', 'idade', 'respostas', 'ligado'...)
//     desmontar() {},           // solta o que a tela guardou (temporizadores, observadores)
//   };
// Regras: texto só por textContent (use el() de dom.js); texto do invasor só em caixaDoInvasor();
// redesenhe só o que mudou; contagens "há N s" e regressivas com ctx.aCadaSegundo(fn).

import geral from './geral.js';
import aovivo from './aovivo.js';
import eventos from './eventos.js';
import acoes from './acoes.js';
import checklist from './checklist.js';
import base from './base.js';
import config from './config.js';
import sistema from './sistema.js';

export const TELAS = [geral, aovivo, eventos, acoes, checklist, base, config, sistema];
