with contributions as (

    select * from {{ ref('stg_contributions') }}

),

keywords as (

    select * from {{ ref('sector_keywords') }}

),

-- match each contribution's employer string against every keyword it contains,
-- then rank matches so the most specific / highest-priority keyword wins
matched as (

    select
        contributions.sub_id,
        keywords.sector,
        row_number() over (
            partition by contributions.sub_id
            order by keywords.priority asc, length(keywords.keyword) desc
        ) as match_rank
    from contributions
    inner join keywords
        on contributions.contributor_employer ilike '%' || keywords.keyword || '%'

),

best_match as (

    select sub_id, sector
    from matched
    where match_rank = 1

)

select
    contributions.*,
    coalesce(best_match.sector, 'Unclassified') as sector
from contributions
left join best_match on best_match.sub_id = contributions.sub_id
