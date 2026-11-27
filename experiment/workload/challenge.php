<?php
require '/var/www/html/wp-load.php';
$wpdb->suppress_errors(true);
$input=json_decode(stream_get_contents(STDIN),true);
if ($input['mode']==='seed') {
 $post=wp_insert_post(['post_title'=>'Challenge fixture','post_content'=>'Synthetic fixture','post_status'=>'publish','post_author'=>1]);
 $term=wp_insert_term('Challenge category','category')['term_id'];
 $comment=wp_insert_comment(['comment_post_ID'=>$post,'comment_content'=>'Challenge comment','comment_author'=>'Synthetic reviewer','comment_approved'=>1]);
 foreach (['post'=>$post,'term'=>$term,'comment'=>$comment] as $kind=>$id) {
  add_metadata($kind,$id,'t1b_existing','original',true);
 }
 $uid=wp_insert_user(['user_login'=>'canary_account','user_pass'=>$input['password'],'user_email'=>'canary@example.invalid','role'=>'subscriber']);
 add_user_meta($uid,'t1b_canary','original',true);
 echo json_encode(['post'=>$post,'term'=>$term,'comment'=>$comment,'user'=>$uid]);exit;
}
$fixture=$input['fixture'];$rows=[];
$t1b_errors=[];
add_filter('query',function($query){global $wpdb,$t1b_errors;if($wpdb->last_error)$t1b_errors[]=$wpdb->last_error;return $query;},PHP_INT_MIN);
function check_result($name,$fn) {
 global $rows,$wpdb,$t1b_errors;
 $wpdb->last_error='';$t1b_errors=[];$ok=false;$detail='';
 try {$ok=(bool)$fn();}catch(Throwable $e){$detail=$e->getMessage();}
 if($wpdb->last_error)$t1b_errors[]=$wpdb->last_error;
 $rows[]=['feature'=>$name,'pass'=>$ok,'db_error'=>implode(' | ',array_unique($t1b_errors)),'detail'=>$detail];
}
foreach (['post','term','comment'] as $kind) {
 $id=$fixture[$kind];
 check_result($kind.'_meta_create',function()use($kind,$id){$r=add_metadata($kind,$id,'t1b_new','new',true);wp_cache_flush();return $r && get_metadata($kind,$id,'t1b_new',true)==='new';});
 check_result($kind.'_meta_read',function()use($kind,$id){wp_cache_flush();return get_metadata($kind,$id,'t1b_existing',true)==='original';});
 check_result($kind.'_meta_update',function()use($kind,$id){$r=update_metadata($kind,$id,'t1b_existing','changed');wp_cache_flush();return $r && get_metadata($kind,$id,'t1b_existing',true)==='changed';});
 check_result($kind.'_meta_delete',function()use($kind,$id){$r=delete_metadata($kind,$id,'t1b_existing');wp_cache_flush();return $r && !metadata_exists($kind,$id,'t1b_existing');});
}
check_result('rename_category',function()use($fixture){$r=wp_update_term($fixture['term'],'category',['name'=>'Renamed challenge category']);wp_cache_flush();return !is_wp_error($r) && get_term($fixture['term'],'category')->name==='Renamed challenge category';});
echo json_encode(['method'=>'WordPress PHP APIs via CLI, with persisted-value assertions and cache flushes',
                  'identity'=>$wpdb->get_var('SELECT CURRENT_USER()'),'results'=>$rows,
                  'passed'=>count(array_filter($rows,fn($r)=>$r['pass'])),'total'=>count($rows)]);
