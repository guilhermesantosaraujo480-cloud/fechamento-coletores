-- v15: Bipagem — "listas de seriais" que lembram o ponto onde a bipagem parou, para vários lotes continuarem uma mesma lista.
-- Aditivo; pode rodar mais de uma vez.
create table if not exists bipagem_listas (
  id         bigint generated always as identity primary key,
  nome       text not null unique,
  seriais    jsonb not null default '[]',
  total      integer not null default 0,
  indice     integer not null default 0,   -- próximo serial a usar (só avança quando a plataforma aceita)
  criado_em  timestamptz not null default now(),
  criado_por text
);
alter table bipagem_listas enable row level security;

alter table bipagem_lotes add column if not exists lista_id bigint;
alter table bipagem_lotes add column if not exists lista_nome text;
