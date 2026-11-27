<?php
define('WP_INSTALLING', true);
require '/var/www/html/wp-load.php';
require_once ABSPATH.'wp-admin/includes/upgrade.php';
$password = trim(stream_get_contents(STDIN));
if (!is_blog_installed()) {
    wp_install('T1 B Research Lab', 'researcher', 'researcher@example.invalid', false, '', $password);
}
$uid = username_exists('researcher');
wp_set_password($password, $uid);
update_option('siteurl', 'http://localhost:8081');
update_option('home', 'http://localhost:8081');
update_option('blog_public', 0);
update_option('default_comment_status', 'open');
update_option('comment_moderation', 0);
update_option('comment_previously_approved', 0);
update_option('permalink_structure', '');
for ($i=1;$i<=30;$i++) {
 if (!get_page_by_path('seed-'.$i, OBJECT, 'post')) {
  wp_insert_post(['post_title'=>'Research seed '.$i,'post_name'=>'seed-'.$i,
   'post_content'=>str_repeat('Synthetic research content for repeatable database measurements. ',20),
   'post_status'=>'publish','post_author'=>$uid,'comment_status'=>'open']);
 }
}
echo json_encode(['version'=>$wp_version,'tables'=>$wpdb->get_col('SHOW TABLES'),
 'posts'=>(int)$wpdb->get_var("SELECT COUNT(*) FROM {$wpdb->posts}")]);
