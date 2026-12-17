select
  to_timestamp(start_time)::date as day,
  count(*) filter (where (select id from heroes where name = 'npc_dota_hero_bex') = any(radiant_team || dire_team)) as played_with_bex,
  count(*) as played_overall
from public_matches
where start_time >= 1796854271
  and lobby_type = 7
group by 1
order by 1
