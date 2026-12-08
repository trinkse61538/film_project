SCHEMA = {
 'FILMS': 'film_id title original_title production_year release_year release_date_vn release_date_world country genres director cast production_companies distributor budget_vnd status source_url updated_at tmdb_id'.split(),
 'BOX_OFFICE': 'snapshot_id film_id as_of revenue_period revenue_vnd tickets scope source_url captured_at'.split(),
 'UPCOMING_PROJECTS': 'project_id film_id title stage genres producer director cast_confirmed cast_negotiating estimated_budget_vnd funding_need partnership information_provider planned_release_date source_url updated_at verification_status'.split(),
 'TALENTS': 'talent_id name role notable_projects agency phone email zalo public_social_url known_by last_contact notes source_url updated_at'.split(),
 'COMPANIES': 'company_id name role source_url updated_at'.split(),
 'FILM_CREDITS': 'credit_id film_id talent_id person_name role source_url updated_at'.split(),
 'NEWS': 'news_id film_id title published_at source_url summary verification_status'.split(),
 'DOCUMENTS': 'document_id film_id filename document_date drive_url access_level notes'.split(),
 'SOURCES': 'source_id name url access_method status notes'.split(),
 'CRAWL_LOG': 'run_id started_at finished_at source status rows_written message'.split(),
 'REVIEW_QUEUE': 'review_id source source_record_id title release_date_vn director source_url captured_at status notes'.split(),
}
