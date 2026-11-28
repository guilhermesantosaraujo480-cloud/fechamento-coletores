-- v14: Bipagem — contas de parceiros, tipos de aparelho cadastráveis e até 10 aparelhos por OS. Aditivo; pode rodar mais de uma vez.
-- (1) Contas da plataforma (a senha é guardada CRIPTOGRAFADA com a CHAVE_CRIPTO; só a chave de serviço acessa)
create table if not exists bipagem_contas (
  id            bigint generated always as identity primary key,
  nome          text not null unique,
  usuario       text not null,
  senha_cifrada text not null,
  ativa         boolean not null default true,
  criado_em     timestamptz not null default now(),
  criado_por    text
);
alter table bipagem_contas enable row level security;

-- (2) Tipos de aparelho acrescentados pelo administrador (os 4 originais continuam no código)
create table if not exists bipagem_equipamentos (
  id         bigint generated always as identity primary key,
  rotulo     text not null unique,   -- nome como aparece no menu da plataforma
  codigo     text not null,          -- o que o robô digita no seletor para escolher o aparelho
  ativo      boolean not null default true,
  criado_em  timestamptz not null default now(),
  criado_por text
);
alter table bipagem_equipamentos enable row level security;

-- (3) Lotes: conta usada e lista de aparelhos (qualquer quantidade de 1 a 10). equip1/equip2 continuam preenchidos.
alter table bipagem_lotes add column if not exists conta_id   bigint;
alter table bipagem_lotes add column if not exists conta_nome text;
alter table bipagem_lotes add column if not exists equips     jsonb not null default '[]'::jsonb;
alter table bipagem_lotes add column if not exists codigos    jsonb not null default '[]'::jsonb;

-- (4) Itens: todos os seriais usados na OS (com mais de 2 aparelhos, serial1/serial2 não bastam)
alter table bipagem_itens add column if not exists seriais_todos text not null default '';
