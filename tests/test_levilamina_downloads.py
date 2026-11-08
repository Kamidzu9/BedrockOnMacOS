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

    def test_full_six_package_client_recipe_needs_no_release_metadata_requests(self):
        packages=enhancements.LEVI_PACKAGES
        contents=[
            {'LeviLamina/manifest.json':b'{"version":"26.60.5"}','LeviLamina/LeviLamina.dll':b'loader'},
            {'bin/PreLoader.dll':b'preloader'}, {'PeEditor.exe':b'editor'},
            {'CrashLogger.exe':b'logger'}, {'loc-1.7.0/lang/en.json':b'{}'}, {'bedrock_runtime_data':b'runtime'}]
        placements=[('dir','LeviLamina','mods/LeviLamina'),('file','bin/PreLoader.dll','PreLoader.dll'),
                    ('file','PeEditor.exe','PeEditor.exe'),('file','CrashLogger.exe','mods/LeviLamina/CrashLogger.exe'),
                    ('dir','lang','mods/LeviLamina/lang'),('file','bedrock_runtime_data','bedrock_runtime_data')]
        responses,pins={},{}
        for (name,version,label),files,(kind,source,dest) in zip(packages,contents,placements):
            repo='LiteLDev/'+name
            url='https://github.com/'+repo+'/releases/download/v'+version+'/fixture.zip'
            data=zip_data(files)
            if name=='levilamina-loc':
                url='https://github.com/'+repo+'/archive/refs/tags/v'+version+'.zip'
                asset={'type':'self','placements':[{'type':kind,'src':source,'dest':dest}]}
            else:
                asset={'type':'zip','urls':[url],'placements':[{'type':kind,'src':source,'dest':dest}]}
                pins[url]={'sha256':hashlib.sha256(data).hexdigest()}
            variant={'platform':'win-x64','assets':[asset]}
            if label:variant['label']=label
            responses['https://raw.githubusercontent.com/'+repo+'/v'+version+'/tooth.json']=json.dumps({'variants':[variant]}).encode()
            responses[url]=data
        def fetch(url,*args):
            self.assertNotIn('api.github.com',url)
            return responses[url]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'sources.lock.json').write_text(json.dumps({'levilamina_client_downloads':pins}))
            with patch.object(enhancements,'ROOT',root),patch.object(enhancements,'fetch',side_effect=fetch):
                enhancements.levi_payload(root/'payload')
            for name in ('PreLoader.dll','PeEditor.exe','bedrock_runtime_data','mods/LeviLamina/LeviLamina.dll','mods/LeviLamina/lang/en.json','mods/LeviLamina/CrashLogger.exe'):
                self.assertTrue((root/'payload'/name).is_file(),name)
            (root/'sources.lock.json').write_text(json.dumps({'levilamina_client_downloads':{k:{'sha256':'0'*64} for k in pins}}))
            with patch.object(enhancements,'ROOT',root),patch.object(enhancements,'fetch',side_effect=fetch),self.assertRaisesRegex(RuntimeError,'SHA-256 check'):
                enhancements.levi_payload(root/'bad')
