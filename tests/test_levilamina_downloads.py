"""The complete client dependency recipe must support pre-digest GitHub releases."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import launcher_enhancements as enhancements


def zip_data(files):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for name,data in files.items():z.writestr(name,data)
    return out.getvalue()


class LeviDownloadTests(unittest.TestCase):
    def test_peeditor_null_digest_uses_the_authors_published_checksum(self):
        url='https://github.com/LiteLDev/PeEditor/releases/download/v3.9.0/peeditor-windows-x64.zip'
        self.assertEqual(enhancements.release_checksum(url,{'digest':None},'PeEditor'),
                         'efd519ea62ef835dc83f4943ab9e1ebd6019e5abc5fec9063349d150efa6d5b0')

    def test_missing_checksum_is_an_actionable_error_and_never_skips_verification(self):
        for digest in (None,'',123,'sha256:bad'):
            with self.subTest(digest=digest), self.assertRaisesRegex(RuntimeError,'No verified checksum'):
                enhancements.release_checksum('https://github.com/unknown/file.zip',{'digest':digest},'Example')

    def test_conflicting_upstream_checksum_is_rejected(self):
        url='https://github.com/LiteLDev/PeEditor/releases/download/v3.9.0/peeditor-windows-x64.zip'
        with self.assertRaisesRegex(RuntimeError,'checksum changed'):
            enhancements.release_checksum(url,{'digest':'sha256:'+'0'*64},'PeEditor')

    def recipe(self, lip=False):
        """Six packages as LeviLamina's client manifest declares them: tooth.json (or lip.toml, format 4, for
        LeviLamina and bedrock-runtime-data) at each tag, archives at each release."""
        packages=[('LeviLamina','26.60.12','client'),('PreLoader','1.16.8',''),('PeEditor','3.9.3',''),
                  ('CrashLogger','1.4.0',''),('levilamina-loc','1.7.0',''),('bedrock-runtime-data','26.60.5-client.20','')]
        contents=[
            {'LeviLamina/manifest.json':b'{"version":"26.60.12"}','LeviLamina/LeviLamina.dll':b'loader'},
            {'bin/PreLoader.dll':b'preloader'}, {'PeEditor.exe':b'editor'},
            {'CrashLogger.exe':b'logger'}, {'loc-1.7.0/lang/en.json':b'{}'}, {'bedrock_runtime_data':b'runtime'}]
        placements=[('dir','LeviLamina/','mods/LeviLamina/'),('file','bin/PreLoader.dll','PreLoader.dll'),
                    ('file','PeEditor.exe','PeEditor.exe'),('file','CrashLogger.exe','mods/LeviLamina/CrashLogger.exe'),
                    ('dir','lang/','mods/LeviLamina/lang/'),('file','bedrock_runtime_data','bedrock_runtime_data')]
        responses,pins,digests={},{},{}
        for (name,version,label),files,(kind,source,dest) in zip(packages,contents,placements):
            repo='LiteLDev/'+name
            url='https://github.com/'+repo+'/releases/download/v'+version+'/fixture.zip'
            data=zip_data(files)
            if name=='levilamina-loc':
                url='https://github.com/'+repo+'/archive/refs/tags/v'+version+'.zip'
                asset={'type':'self','placements':[{'type':kind,'src':source,'dest':dest}]}
            else:
                asset={'type':'zip','urls':['https://{{tooth}}/releases/download/v{{version}}/fixture.zip'],
                       'placements':[{'type':kind,'src':source,'dest':dest}]}
                digests[url]=hashlib.sha256(data).hexdigest()
            raw='https://raw.githubusercontent.com/'+repo+'/v'+version+'/'
            if lip and name in ('LeviLamina','bedrock-runtime-data'):
                place=', '.join('{ src = "%s", dest = "%s" }'%(source,dest) for _ in [0])
                responses[raw+'lip.toml']=('format = 4\nid = "github.com/%s"\nversion = "%s"\n'
                    '[[variants.""]]\nside = "server"\nplatform = "win-x64"\n'
                    '[[variants."".assets]]\ntype = "zip"\nurls = ["https://{{id}}/releases/download/v{{version}}/server.zip"]\n'
                    '[[variants.""]]\nside = "client"\nplatform = "win-x64"\n'
                    '[[variants."".assets]]\ntype = "zip"\nurls = ["https://{{id}}/releases/download/v{{version}}/fixture.zip"]\n'
                    'place = [%s]\n'%(repo,version,place)).encode()
            else:
                variant={'platform':'win-x64','assets':[asset]}
                if label:variant['label']=label
                responses[raw+'tooth.json']=json.dumps({'format_version':3,'variants':[variant]}).encode()
            responses[url]=data
        release={'version':'26.60.12','gameVersion':'1.26.60.5','asset':None,'dependencies':{
            'github.com/LiteLDev/PreLoader':'1.16.8','github.com/LiteLDev/PeEditor':'3.9.3',
            'github.com/LiteLDev/CrashLogger':'1.4.0','github.com/LiteLDev/levilamina-loc':'1.7.0',
            'github.com/LiteLDev/bedrock-runtime-data':'26.60.5-client.20'}}
        return responses,digests,release

    def run_payload(self,root,responses,release,pins,destination='payload',api=None):
        requests=[]
        def fetch(url,*args):
            requests.append(url)
            if url.startswith('https://api.github.com/'):
                if api is None:self.fail('unexpected release metadata request: '+url)
                return json.dumps(api(url)).encode()
            if url not in responses:raise enhancements.NotFound(url)
            return responses[url]
        (root/'sources.lock.json').write_text(json.dumps({'levilamina_client_downloads':pins}))
        with patch.object(enhancements,'ROOT',root),patch.object(enhancements,'fetch',side_effect=fetch):
            installed=enhancements.levi_payload(root/destination,release)
        return installed,requests

    def test_full_six_package_client_recipe_needs_no_release_metadata_requests_when_pinned(self):
        responses,digests,release=self.recipe()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            installed,_=self.run_payload(root,responses,release,{u:{'sha256':h} for u,h in digests.items()})
            self.assertEqual(installed['LeviLamina'],'26.60.12');self.assertEqual(installed['PeEditor'],'3.9.3')
            for name in ('PreLoader.dll','PeEditor.exe','bedrock_runtime_data','mods/LeviLamina/LeviLamina.dll','mods/LeviLamina/lang/en.json','mods/LeviLamina/CrashLogger.exe'):
                self.assertTrue((root/'payload'/name).is_file(),name)
            with self.assertRaisesRegex(RuntimeError,'SHA-256 check'):
                self.run_payload(root,responses,release,{u:{'sha256':'0'*64} for u in digests},'bad')

    def test_lip_toml_manifests_and_wildcard_dependencies_use_published_digests(self):
        responses,digests,release=self.recipe(lip=True)
        release['dependencies']['github.com/LiteLDev/PeEditor']='3.9.*'
        release['dependencies']['github.com/LiteLDev/CrashLogger#client']=release['dependencies'].pop('github.com/LiteLDev/CrashLogger')
        def api(url):
            if url.startswith('https://api.github.com/repos/LiteLDev/PeEditor/releases?'):
                # the newest full release matching 3.9.*; a newer pre-release and other lines are passed over
                return [{'tag_name':t,'prerelease':t.endswith('rc.1'),'assets':assets('LiteLDev/PeEditor',t)}
                        for t in ('v3.10.0','v3.9.4-rc.1','v3.9.3','v3.9.0')]
            repo,tag=url.split('/repos/')[1].split('/releases/tags/')
            return {'tag_name':tag,'assets':assets(repo,tag)}
        def assets(repo,tag):
            return [{'browser_download_url':u,'digest':'sha256:'+h} for u,h in digests.items() if '/'+repo+'/' in u and '/'+tag+'/' in u]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            release['asset']={'url':'https://github.com/LiteLDev/LeviLamina/releases/download/v26.60.12/fixture.zip',
                              'sha256':digests['https://github.com/LiteLDev/LeviLamina/releases/download/v26.60.12/fixture.zip']}
            installed,requests=self.run_payload(root,responses,release,{},api=api)
            self.assertEqual(installed['PeEditor'],'3.9.3')
            self.assertTrue((root/'payload/mods/LeviLamina/LeviLamina.dll').is_file())
            self.assertTrue((root/'payload/bedrock_runtime_data').is_file())
            # LeviLamina's own digest comes from the index: no metadata request for it
            self.assertFalse(any('/repos/LiteLDev/LeviLamina/' in u for u in requests))
            # every download is from a LiteLDev release (or the language pack's tagged source)
            for url in requests:
                self.assertTrue(url.startswith(('https://github.com/LiteLDev/','https://raw.githubusercontent.com/LiteLDev/',
                                                'https://api.github.com/repos/LiteLDev/')),url)
            release['asset']['sha256']='1'*64
            with self.assertRaisesRegex(RuntimeError,'SHA-256 check'):
                self.run_payload(root,responses,release,{},'bad',api=api)

    def test_a_dependency_outside_liteldev_is_refused(self):
        release={'version':'26.60.12','gameVersion':'1.26.60.5','asset':None,
                 'dependencies':{'github.com/someone/Other':'1.0.0'}}
        with patch.object(enhancements,'fetch') as fetch,self.assertRaisesRegex(RuntimeError,'does not download'):
            enhancements.levi_plan(release)
        fetch.assert_not_called()

    def test_an_asset_url_outside_the_packages_releases_is_refused(self):
        manifest=json.dumps({'format_version':3,'variants':[{'label':'client','platform':'win-x64','assets':[
            {'type':'zip','urls':['https://github.com/LiteLDev/Other/releases/download/v1/x.zip'],'placements':[]}]}]}).encode()
        def fetch(url,*args):
            if url.endswith('tooth.json'):return manifest
            raise enhancements.NotFound(url)
        with patch.object(enhancements,'fetch',side_effect=fetch),self.assertRaisesRegex(RuntimeError,'Invalid official'):
            enhancements.levi_plan({'version':'26.60.12','asset':None,'dependencies':{}})
