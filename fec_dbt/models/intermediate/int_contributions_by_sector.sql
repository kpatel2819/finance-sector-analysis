with contributions as (
 
    select * from {{ ref('stg_contributions') }}
 
),
 
cleaned as (
 
    select
        sub_id,
        ' ' || trim(regexp_replace(lower(coalesce(contributor_employer, '')), '[^a-z0-9&]+', ' ', 'g')) || ' ' as employer,
        ' ' || trim(regexp_replace(lower(coalesce(contributor_occupation, '')), '[^a-z0-9&]+', ' ', 'g')) || ' ' as occupation
    from contributions
 
),
 
keywords as (
 
    select
        trim(regexp_replace(lower(keyword), '[^a-z0-9&]+', ' ', 'g')) as keyword,
        sector,
        priority
    from {{ ref('sector_keywords') }}
 
),
 
matched as (
 
    select cleaned.sub_id, keywords.sector, keywords.priority, keywords.keyword, 1 as source_rank
    from cleaned
    inner join keywords
        on cleaned.employer like '% ' || keywords.keyword || ' %'
        or cleaned.employer like '% ' || keywords.keyword || 's %'
 
    union all
 
    select cleaned.sub_id, keywords.sector, keywords.priority, keywords.keyword, 2 as source_rank
    from cleaned
    inner join keywords
        on cleaned.occupation like '% ' || keywords.keyword || ' %'
        or cleaned.occupation like '% ' || keywords.keyword || 's %'
 
),
 
-- keep one match per contribution: highest priority, then the longest keyword.
-- the last two columns only break ties, so results don't change between runs
ranked as (
 
    select
        sub_id,
        sector,
        row_number() over (
            partition by sub_id
            order by source_rank, priority, length(keyword) desc, keyword, sector
        ) as match_rank
    from matched
 
),
 
best_match as (
 
    select sub_id, sector
    from ranked
    where match_rank = 1
 
)
 
select
    contributions.*,
    coalesce(best_match.sector, 'Unclassified') as sector
from contributions
left join best_match on best_match.sub_id = contributions.sub_id
 