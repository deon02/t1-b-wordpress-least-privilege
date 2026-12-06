const PptxGenJS = require('pptxgenjs');
const p = new PptxGenJS();
p.layout='LAYOUT_WIDE'; p.author='Deon Hyskollari'; p.title='Testing the Limits of Least Privilege in WordPress'; p.lang='en-US';
const ink='122C39', muted='4B6470', accent='007664', paper='F6FAF9', line='C5DDDA', red='9E3B34';
const report='Testing the Limits of Least Privilege in WordPress, final T1-B paper and replication package';
function txt(s,t,x,y,w,h,opts={}) {
 s.addText(t,{x,y,w,h,margin:0,fontFace:'Arial',fontSize:21,color:ink,valign:'mid',...opts});
}
function rule(s,x,y,w){s.addShape(p.ShapeType.line,{x,y,w,h:0,line:{color:line,width:1}});}
function notes(s,cue,source=report){s.addNotes([cue,'','Evidence: '+source]);}
function slide(title,sub){
 const s=p.addSlide(); s.background={color:paper};
 txt(s,title,.72,.53,11.9,.66,{fontSize:33,bold:true,objectName:'Title'});
 txt(s,sub,.74,1.3,11.85,.56,{fontSize:18,color:muted,objectName:'Subtitle'});
 rule(s,.74,6.88,11.85);
 txt(s,'T1-B  /  Software and Database Security',.74,7,10,.23,{fontSize:11,color:muted});
 s.addText(String(p._slides.length),{x:12.13,y:7,w:.45,h:.23,margin:0,align:'right',fontFace:'Arial',fontSize:11,color:muted});
 return s;
}
function block(s,x,y,w,label,body){
 txt(s,label,x,y,w,.33,{fontSize:20,bold:true,color:accent});
 txt(s,body,x,y+.43,w,.84,{fontSize:21,valign:'top'});
}
function big(s,x,y,w,value,label,color=accent) {
 txt(s,value,x,y,w,.9,{color,fontSize:53,bold:true});
 txt(s,label,x,y+1.02,w,.76,{fontSize:20,valign:'top'});
}
function table(s,rows,widths,{y=2.08,fontSize=17,rowH=.5}={}){
 const cells=rows.map((row,i)=>row.map(cell=>({text:String(cell),options:{bold:i===0,fill:i===0?ink:i%2?'FFFFFF':'EAF4F2',color:i===0?'FFFFFF':ink}})));
 s.addTable(cells,{x:.74,y,w:11.85,colW:widths,rowH,fontFace:'Arial',fontSize,margin:[5,9,5,9],border:{type:'none'},valign:'mid',autoPage:false});
}
let s=p.addSlide();s.background={color:ink};
s.addShape(p.ShapeType.rect,{x:.77,y:1.37,w:.1,h:3.37,line:{transparency:100},fill:{color:'5BDCC0'}});
txt(s,'T1-B Research Defence',1.06,1.47,11,.4,{color:'79E2CA',fontSize:19,bold:true});
txt(s,'Testing the Limits of Least\nPrivilege in WordPress',1.06,2.08,11.3,2,{color:'FFFFFF',fontSize:46,bold:true,objectName:'Title'});
txt(s,'Deon Hyskollari\nSoftware and Database Security',1.08,5.52,11,1,{color:'D7E9E7',fontSize:18});
notes(s,'Start with a question the class can follow. When you edit a WordPress post, how much power does WordPress need over the database to save it? I tested that in a local lab using the same application and different database accounts.');

s=slide('What happens when you click Save?','The lab ran WordPress 6.8.3 and MariaDB 11.4.13 in Docker with synthetic data');
block(s,.76,2.26,5.45,'WordPress administrator','Signs in and requests a change, such as editing a post or renaming a category.');
block(s,6.73,2.26,5.65,'Database account','WordPress uses this account to save the change. MariaDB checks its permissions.');
rule(s,.76,3.95,11.8);
block(s,.76,4.34,5.45,'Runtime account','Handles everyday actions such as reading posts and saving edits.');
block(s,6.73,4.34,5.65,'Maintenance account','Handles schema changes when an upgrade needs them.');
notes(s,'The same WordPress administrator can click the same button with either setup. What I changed was the account WordPress used behind the scenes. I asked whether normal features kept working, whether performance changed, and what the restricted account could still do.');

s=slide('What the 23 original checks did','Playwright checked the browser. WordPress REST API requests performed most changes');
table(s,[['Area','Actions automated by the script','Checks'],['Admin','Sign in and open the dashboard','2'],['Posts','Publish, view, edit, trash, restore and permanently delete','6'],['Pages','Create and delete a page','2'],['Categories and tags','Create both, assign both to a post and delete each','5'],['Media','Upload and delete an image','2'],['Comments','Add a comment, hold it for moderation and delete it','3'],['Users','Create a user, edit their description and delete them','3']],[2.25,8.32,1.28],{fontSize:17,rowH:.5});
notes(s,'Use Edit Post as the example. The script sends WordPress the new text, opens the public page and checks that the new text appears. The 23 are the individual checks in our own script. These are functional checks, separate from the k6 timing runs.',report+' and experiment/workload/functional.py');

s=slide('Every original check passed with 48 permissions','I ran the same 23 checks five times with each account');
table(s,[['Account','Granted','Used in the checks','Unused share (PGR)','Passed'],['Original baseline','163','37','77.3%','115/115'],['Broad DML','48','37','22.9%','115/115']],[3,1.45,2.24,2.75,2.41],{fontSize:17,rowH:.65});
block(s,.76,4.65,5.57,'How 48 was counted','Four permissions on each of 12 tables. For example, UPDATE on two tables counts twice.');
block(s,6.74,4.65,5.56,'How PGR was counted','Privilege Gap Ratio is the share of granted permissions the tested actions did not use.');
notes(s,'Broad DML means SELECT, INSERT, UPDATE and DELETE across the WordPress tables. I used the database query logs to identify the SQL action and the table it touched. The 37 observed units are distinct pairs. In the baseline, 126 of 163 were unused. With Broad DML, 11 of 48 were unused.');

s=slide('37 permissions covered the first checklist','I built a table-by-table policy from the SQL commands recorded during those 23 checks');
big(s,.76,2.34,4.5,'37','Permissions found in the query logs');
big(s,6.7,2.34,5.7,'23/23','Original checks passed when replayed');
rule(s,.76,4.65,11.8);
txt(s,'All 37 granted permissions were used, so PGR was 0% for those checks.',.76,4.97,11.7,.74,{fontSize:24,bold:true});
notes(s,'This replay confirms that the policy covers the same actions that produced the logs. The original list included creating a category. It never asked WordPress to rename one. I froze the 37-permission account before trying the additional actions.');

s=slide('Renaming a category exposed a missing permission','I added 13 checks to see how the 37-permission account handled actions outside the first checklist');
table(s,[['New checks','What failed with 37 permissions'],['Post metadata (4)','Editing an existing value'],['Category metadata (4)','Adding, editing and deleting a value'],['Comment metadata (4)','Adding, editing and deleting a value'],['Category name (1)','Saving a new name for an existing category']],[4.2,7.65],{fontSize:18,rowH:.55});
txt(s,'5 passed and 8 failed. The rename needed UPDATE on wp_terms.',.76,5.55,11.7,.59,{fontSize:23,bold:true,color:red});
notes(s,'Metadata means extra fields attached to an item. The PHP checks called WordPress functions and read back the saved value. In the rename test, the category kept its original name. A missing permission never enters the PGR denominator. We chose these additional actions after inspecting the first results to probe likely gaps.',report+' and experiment/workload/challenge.php');

s=slide('Eight additional permissions repaired the account','I reran both checklists after adding the permissions behind the failures');
s.addChart(p.ChartType.bar,[
 {name:'Granted',labels:['Broad DML','Observed','Repaired'],values:[48,37,45]},
 {name:'Required by expanded workload',labels:['Broad DML','Observed','Repaired'],values:[45,45,45]}
],{x:.73,y:2.05,w:7.57,h:4.49,barDir:'col',barGrouping:'clustered',
 catAxisLabelFontFace:'Arial',catAxisLabelFontSize:15,valAxisLabelFontFace:'Arial',valAxisLabelFontSize:12,
 dataLabelFontFace:'Arial',dataLabelFontSize:14,chartColors:['758B95',accent],showLegend:true,
 legendPos:'b',legendFontSize:13,showValue:true,showTitle:false,valAxisMinVal:0,valAxisMaxVal:55,
 valAxisMajorUnit:10,showValAxisTitle:true,valAxisTitle:'Permission units',valAxisTitleFontSize:13,
 showBorder:false});
big(s,8.72,2.27,3.85,'37 + 8 = 45','Permissions in the repaired account');
big(s,8.72,4.38,3.85,'108/108','Passed across three runs of all 36 checks');
notes(s,'An obvious question is why I went further if 48 worked. The large reduction was 163 to 48. The 37 and 45 comparison shows how a policy built from logs can miss legitimate features. The repair is sufficient for these 36 checks in this lab. I would need broader validation to establish a minimum for other setups.');

s=slide('Response times were close in the k6 runs','Five paired runs compared the original account with the 48-permission Broad DML account');
table(s,[['Metric','Baseline','Broad DML'],['Median response time','19.10 ms','19.07 ms'],['p95 response time','21.82 ms','21.85 ms'],['Throughput','224.72 requests/s','224.78 requests/s']],[5.15,3.35,3.35],{fontSize:19,rowH:.64});
block(s,.76,5.02,11.72,'How certain was the p95 result?','The 95% interval for the paired change ran from −6.18% to +6.64%, beyond the planned ±5% margin.');
notes(s,'p95 means that 95 percent of requests took that long or less. Across 67,455 requests there were zero failed checks. The timing interval extends beyond the planned margin, so the experiment did not establish performance equivalence. The repaired account had later descriptive timing runs on a different batch and fixture.');

s=slide('The runtime account could still edit data','I checked what MariaDB would allow on synthetic data in the lab');
block(s,.76,2.23,5.55,'MariaDB blocked','Creating a table, changing its structure and dropping a table.');
block(s,6.74,2.23,5.55,'MariaDB still allowed','Editing a post, deleting a comment and changing user data.');
rule(s,.76,4.26,11.8);
txt(s,'The account lost power over the database structure and kept write access for tested features.',.76,4.65,11.75,.96,{fontSize:24,bold:true});
notes(s,'Explain the difference between deleting one comment and dropping an entire database table. The capability checks measured what the account could do in the lab. They were benign SQL checks on synthetic data.');

s=slide('All 36 checks passed after the upgrade','I upgraded WordPress from 6.8.3 to 6.9 using the maintenance account');
block(s,.76,2.22,5.55,'During the upgrade','The maintenance account had the permissions needed to update the database schema.');
block(s,6.73,2.22,5.6,'After the upgrade','I switched WordPress back to the repaired runtime account and verified its database identity.');
big(s,.76,4.45,10.3,'36/36','Functional checks passed after switching back');
notes(s,'In the upgrade test, the database schema version moved from 60421 to 60717. I verified that WordPress had returned to the wp_refined database identity before running the checks.');

s=slide('What the experiment showed','One WordPress application, one synthetic dataset and a defined set of features');
block(s,.76,2.24,11.6,'Everyday WordPress actions can run with fewer permissions','The repaired account passed the expanded tests with 45 of the baseline’s 163 permissions.');
block(s,.76,3.75,11.6,'Test new actions before relying on a policy built from logs','The first 23 checks missed permissions needed for category renaming and other metadata changes.');
txt(s,'Acknowledgement  ChatGPT assisted with code, automation, literature discovery and drafting.',.76,6.34,11.5,.34,{fontSize:13,color:muted});
notes(s,'Close with the practical takeaway. If I had stopped when the first 23 passed, I would have kept the 37-permission policy and missed the rename failure. Broader testing exposed what to fix, and the repaired policy passed again after a real upgrade. Thank the class and invite questions.');
p.writeFile({fileName:require('path').join(__dirname,'..','T1-B_Defence_Revised_English.pptx')});
