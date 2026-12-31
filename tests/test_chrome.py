from pathlib import Path
import json
import runpy
import subprocess
import unittest

root=Path(__file__).resolve().parents[1]
normalize=runpy.run_path(str(root/'scripts/douyin-chrome.py'))['normalize']


class Chrome(unittest.TestCase):
    def test_redaction_and_partial(self):
        row=dict(id='1234567890123456789',author='作者',caption='文字 https://example.org/test 1234567890123456789',
                 likes='3.2万',extra='secret')
        r=normalize(dict(state='ok',complete=True,rows=[row,row]),b'x'*32)
        self.assertFalse(r['complete'])
        self.assertEqual(r['total'],1)
        self.assertEqual(r['rows'][0]['likes_display'],'3.2万')
        for text in (row['id'],'example.org','secret'):
            self.assertNotIn(text,json.dumps(r))

    def test_no_false_empty(self):
        for data in (dict(state='open_favorites'),dict(state='ok',rows=[]),dict(state='ok',rows=[dict(id='bad')])):
            with self.assertRaises(ValueError):
                normalize(data,b'x'*32)

    def test_scoped_dom(self):
        fn=(root/'services/douyin_favorites.js').read_text()
        js="""
        const location=new URL('https://www.douyin.com/user/self')
        const card={origin:location.origin,pathname:'/video/1234567890123456789',innerText:'123\\n作品',querySelector:()=>({alt:'作者：作品'})}
        const list={innerText:'暂时没有更多了',querySelectorAll:()=>[card]}
        let tabs=['收藏','视频']
        const document={querySelectorAll:q=>q.startsWith('[role')?tabs.map(innerText=>({innerText})):[card,card],
                        querySelector:q=>q.includes('user-favorite-list')?list:null}
        const read=("""+fn+""")
        const result=read()
        tabs=['喜欢','视频']
        console.log(JSON.stringify([result,read()]))
        """
        data,wrong=json.loads(subprocess.check_output(['node','-e',js]))
        self.assertEqual(wrong['state'],'open_favorites')
        self.assertTrue(data['complete'])
        self.assertEqual(len(data['rows']),1)
        self.assertEqual(data['rows'][0]['author'],'作者')
