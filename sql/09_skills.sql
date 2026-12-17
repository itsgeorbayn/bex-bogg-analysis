with lvl_abilities as (
    select pm.match_id,
           (e.value ->> 'level')::int   as level,
           (e.value ->> 'ability')::int as ability,
           (e.value ->> 'time')::int    as time,
           (pm.is_radiant = p.radiant_win) as win
    from player_matches pm
    cross join lateral jsonb_array_elements(pm.ability_upgrades) as e(value)
    join public_matches p
    on pm.match_id = p.match_id
    where pm.hero_id = 150
),
cte as (
    select *, row_number() over (partition by match_id, ability_level order by level) first_maxed from (
        select match_id, ability, level, win, time, row_number() over (partition by match_id, ability order by time) ability_level
        from lvl_abilities
        where ability in (1964, 1968, 1970)
    ) tmp
    where ability_level = 4
)
select a.name,
    count(win) as c,
    round(1.0 * count(win) / (select count(*) from cte where first_maxed = 1), 3) proportion,
    round(avg(win::int), 3) as wr,
    round(avg(win::int) - 1.96 * sqrt(avg(win::int) * (1 - avg(win::int)) / count(win)), 3) as ci_low,
    round(avg(win::int) + 1.96 * sqrt(avg(win::int) * (1 - avg(win::int)) / count(win)), 3) as ci_high,
    round(avg(level), 1) as avg_level_of_4th_point
from cte c
join abilities a
on a.id = c.ability
where first_maxed = 1
group by a.name
order by c desc;

with lvl_abilities as (
    select pm.match_id,
           (e.value ->> 'level')::int   as level,
           (e.value ->> 'ability')::int as ability,
           (e.value ->> 'time')::int    as time,
           (pm.is_radiant = p.radiant_win) as win
    from player_matches pm
    cross join lateral jsonb_array_elements(pm.ability_upgrades) as e(value)
    join public_matches p
    on pm.match_id = p.match_id
    where pm.hero_id = 150
),
maxed_abilities as (
    select *, row_number() over (partition by match_id, ability_level order by level) first_maxed
    from (
        select match_id, ability, level, win, time, row_number() over (partition by match_id, ability order by time) ability_level
        from lvl_abilities
        where ability in (1964, 1968, 1970)
    ) tmp
    where tmp.ability_level = 4
),
bex_first_skill as (
    select ma.ability, ma.level, ma.win, ma.time,
        case
            when pa.pos in (1, 2, 3) then 'core'
            when pa.pos in (4, 5) then 'sup'
            else 'unknown'
        end as position,
        case
            when p.duration < 35 * 60 then '1: <35'
            when p.duration < 45 * 60 then '2: 35-45'
            else '3: 45+'
        end as bucket
    from maxed_abilities ma
    join public_matches p
    on ma.match_id = p.match_id
    join pos_all pa
    on ma.match_id = pa.match_id
    and pa.hero_id = 150
    where ma.first_maxed = 1
),
cte as (
    select ability, position, bucket,
        count(win) as c,
        round(count(win)::numeric / sum(count(win)) over (partition by position, bucket), 3) as proportion,
        round(avg(win::int), 3) as wr,
        round(avg(win::int) - 1.96 * sqrt(avg(win::int) * (1 - avg(win::int)) / count(win)), 3) as ci_low,
        round(avg(win::int) + 1.96 * sqrt(avg(win::int) * (1 - avg(win::int)) / count(win)), 3) as ci_high,
        round(avg(level), 1) as avg_level_of_4th_point
    from bex_first_skill
    group by ability, position, bucket
)
select cte.position, cte.bucket, a.name, cte.c, cte.proportion, cte.wr, cte.ci_low, cte.ci_high, cte.avg_level_of_4th_point
from cte
join abilities a
on a.id = cte.ability
order by cte.position, cte.bucket, cte.c desc;
