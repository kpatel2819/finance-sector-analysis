with source as (

    select * from {{ source('fec_raw', 'raw_contributions') }}

),

cleaned as (

    select
        sub_id,
        race_id,
        candidate_id,
        committee_id,
        trim(contributor_name) as contributor_name,
        nullif(trim(contributor_employer), '') as contributor_employer,
        nullif(trim(contributor_occupation), '') as contributor_occupation,
        contribution_receipt_amount,
        contribution_receipt_date
    from source

)

select * from cleaned
