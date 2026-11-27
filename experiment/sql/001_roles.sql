-- Replace the password placeholder through the setup runner; never commit secrets.
CREATE USER IF NOT EXISTS 'wp_runtime'@'%' IDENTIFIED BY '__RUNTIME_PASSWORD__';
GRANT SELECT, INSERT, UPDATE, DELETE ON wordpress.* TO 'wp_runtime'@'%';
-- wp_owner is provisioned by the MariaDB image with ALL PRIVILEGES on wordpress.*.
-- It has no global privileges and no GRANT OPTION; keep it out of everyday requests.
