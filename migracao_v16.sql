-- v16: Bipagem — histórico global de seriais já usados na plataforma (todas as contas juntas).
-- O robô consulta antes de digitar e já começa no primeiro "ponto" livre, sem ficar tentando ponto por ponto. Aditivo; pode rodar mais de uma vez.
create table if not exists bipagem_seriais_usados (
  serial     text primary key,                      -- exatamente como foi digitado (com os pontos no fim)
  origem     text not null default 'aceito',        -- aceito | recusado (a plataforma disse que já existia) | importado
  lote_id    bigint,
  os         text,
  criado_em  timestamptz not null default now()
);
alter table bipagem_seriais_usados enable row level security;

-- Importa o que os lotes antigos já bipaginaram (OS ok/verificar). Um serial com N pontos implica que as versões
-- com menos pontos também já existiam (a plataforma as recusou), então entram juntas.
insert into bipagem_seriais_usados (serial, origem, lote_id, os)
select distinct on (v.serial) v.serial, 'importado', v.lote_id, v.os
from (
  select i.lote_id, i.os,
         regexp_replace(s.serial, '\.+$', '') || repeat('.', g.n) as serial
  from bipagem_itens i
  cross join lateral regexp_split_to_table(
      coalesce(nullif(i.seriais_todos, ''), concat_ws(' + ', nullif(i.serial1, ''), nullif(i.serial2, ''))), ' \+ ') as s(serial)
  cross join lateral generate_series(0, length(s.serial) - length(regexp_replace(s.serial, '\.+$', ''))) as g(n)
  where i.status in ('ok', 'verificar') and btrim(s.serial) <> ''
) v
order by v.serial, v.lote_id
on conflict (serial) do nothing;
