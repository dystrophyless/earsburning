CREATE TABLE IF NOT EXISTS fit_matches (
    account TEXT NOT NULL, product TEXT NOT NULL, post TEXT NOT NULL,
    post_digest TEXT NOT NULL, facts_digest TEXT NOT NULL, model TEXT NOT NULL,
    evaluator TEXT NOT NULL, summary TEXT NOT NULL,
    PRIMARY KEY (account, product, post, post_digest, facts_digest, model, evaluator)
);
