"""Офлайн-проверка меню и загрузки документов. Токен не нужен."""
import io
import os
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from email.parser import BytesParser
import bot
import guide as g

class Checks(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ, {'DEEPSEEK_API_KEY':''})
        env.start()
        self.addCleanup(env.stop)

    def test_graph(self):
        queue=['/start']
        seen=set()
        while queue:
            k=queue.pop()
            if k in seen:continue
            seen.add(k)
            text,buttons=bot.reply(k)
            self.assertTrue(0<len(text)<4096)
            self.assertNotIn('пока нет точного ответа',text,k)
            self.assertTrue(buttons)
            queue.extend(buttons)
        self.assertEqual(set(g.PAGES)-seen,set())
        self.assertEqual(len(g.CODES),28)
        self.assertEqual(len(g.APKEYS),11)
        for k in g.CODES:
            self.assertIn('Документы и условия',bot.reply(k)[0])
            self.assertIn('стр.',bot.reply(k)[0])

    def test_grants(self):
        for scores,amount in [([1,4,199],'3 000'),([200,249],'4 000'),([250,269],'8 000'),([270,289,290,300,310],'12 000')]:
            for n in scores:
                self.assertTrue(bot.respond(str(n),g.FIRST)[0].startswith(amount),n)
        for q,amount in [('отличник','12 500'),('ударница','7 500'),('у меня 4 и 5','7 500'),('я первак 254 балла','8 000'),('магистратура','5 000')]:
            self.assertTrue(bot.reply(q)[0].startswith(amount),q)
        for q in ['я не первак','я на 4 курсе','после сессии','я на 5 курсе']:
            self.assertIn('Ударник',bot.reply(q)[1])
        self.assertNotIn('₽',bot.reply('социальная стипендия')[0])
        self.assertNotIn('₽',bot.reply('Есть тройка или долг')[0])

    def test_aid(self):
        for q,key in [('проезд домой','3.1'),('лекарства','4.4'),('справка донору','1.4'),('рождение ребенка','2.10'),('категория 2.3','2.3')]:
            self.assertIn('категория '+key,bot.reply(q)[0])
        self.assertIn('общежитии',bot.reply('живу в общаге')[0])
        self.assertIn('неполучение',bot.reply('не получаю стипендию')[0])
        self.assertEqual(bot.respond('заявление на карту МИР')[2],'zayavl_mir.pdf')
        self.assertIsNone(bot.respond('../bot.py')[2])

    def test_telegram(self):
        with patch.object(bot,'post') as post, patch.object(bot,'urlopen') as net:
            sessions={}
            def send(q,i=1):
                bot.deliver('https://example.invalid/',{'chat':{'id':i},'text':q},sessions)
            send('первак')
            send('4',2)
            self.assertTrue(post.call_args.args[1]['text'].startswith('7 500'))
            send('4')
            self.assertTrue(post.call_args.args[1]['text'].startswith('3 000'))
            for key,filename in g.DOCS.items():
                net.return_value=io.BytesIO(b'{"ok":true}')
                send(key)
                req=net.call_args.args[0]
                self.assertTrue(req.full_url.endswith('/sendDocument'))
                message=BytesParser().parsebytes(('Content-Type: '+req.get_header('Content-type')+'\r\n\r\n').encode()+req.data)
                field,doc=message.get_payload()
                self.assertEqual(field.get_payload(),'1')
                self.assertEqual(doc.get_filename(),filename)
                self.assertEqual(doc.get_payload(decode=True),(g.DIR/filename).read_bytes())
            self.assertEqual(net.call_count,5)
            net.side_effect=TimeoutError
            send(g.FORM)
            self.assertIn('Не удалось',post.call_args.args[1]['text'])
            self.assertIn('word/document.xml',ZipFile(g.DIR/'application2022.docx').namelist())

if __name__=='__main__':
    unittest.main()
