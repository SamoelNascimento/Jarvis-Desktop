# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Local user-operated Gmail setup. Never print or log the app password."""
import imaplib
import threading
import queue
import time
import tkinter as tk
from tkinter import ttk
from ultron.gmail_credentials import save

root = tk.Tk()
root.title('Conectar Gmail ao Jarvis')
root.geometry('700x480')
root.minsize(650, 450)
root.resizable(True, True)
events = queue.Queue()
testing_since = None
frame = ttk.Frame(root, padding=22)
frame.pack(fill='both', expand=True)
ttk.Label(frame, text='Gmail no seu resumo de boas-vindas', font=('Segoe UI', 14, 'bold')).pack(anchor='w')
ttk.Label(frame, text='Use uma senha de app do Google. Não use a senha normal da conta.\nA senha será protegida pelo Windows e não será enviada ao chat.', wraplength=530).pack(anchor='w', pady=(10, 14))
ttk.Label(frame, text='Conta Gmail').pack(anchor='w')
address = ttk.Entry(frame, width=65)
address.pack(fill='x', pady=(2, 10))
ttk.Label(frame, text='Senha de app de 16 caracteres').pack(anchor='w')
password = ttk.Entry(frame, show='●', width=65)
password.pack(fill='x', pady=(2, 10))
status = tk.StringVar(value='Crie uma senha de app chamada Jarvis e cole acima.')
ttk.Label(frame, textvariable=status, wraplength=610, foreground='#164a75').pack(anchor='w', pady=(8, 10))


def connect():
    global testing_since
    user = address.get().strip()
    secret = password.get().replace(' ', '').strip()
    if user.count('@') != 1 or not user.split('@')[0] or not user.lower().endswith('@gmail.com'):
        status.set('Digite seu endereço completo do Gmail.')
        return
    if len(secret) != 16:
        status.set('A senha de app precisa ter 16 caracteres, sem contar os espaços.')
        return
    button.configure(state='disabled')
    testing_since = time.monotonic()
    status.set('Testando acesso de leitura ao Gmail…')

    def work():
        try:
            with imaplib.IMAP4_SSL('imap.gmail.com', timeout=20) as connection:
                events.put(('progress', 'Conectado ao servidor. Validando a senha de app…'))
                connection.login(user, secret)
                events.put(('progress', 'Login aceito. Verificando acesso à caixa de entrada…'))
                result, _ = connection.select('INBOX', readonly=True)
                if result != 'OK':
                    raise RuntimeError('inbox unavailable')
            save(user, secret)
            events.put(('success', None))
        except imaplib.IMAP4.error:
            events.put(('error', 'O Google recusou o acesso. Confira se a senha de app foi criada na conta informada. Não use a senha normal da conta.'))
        except Exception:
            events.put(('error', 'Não foi possível conectar ou salvar. Confira a internet e tente novamente. Nenhuma senha foi enviada ao chat.'))
    threading.Thread(target=work, daemon=True).start()


def finish(text):
    global testing_since
    testing_since = None
    status.set(text)
    button.configure(state='normal')


def success():
    global testing_since
    testing_since = None
    password.delete(0, 'end')
    status.set('Conectado! Os próximos resumos incluirão seus e-mails não lidos. Pode fechar esta janela.')
    button.configure(text='Conectado', state='disabled')


button = ttk.Button(frame, text='Testar e conectar Gmail', command=connect)
button.pack(anchor='e', pady=(12, 8), ipady=6)


def poll_results():
    try:
        while True:
            kind, message = events.get_nowait()
            if kind == 'success':
                success()
            elif kind == 'error':
                finish(message)
            else:
                status.set(message)
    except queue.Empty:
        pass
    if testing_since is not None and time.monotonic() - testing_since > 25:
        status.set('O Google está demorando para responder. Aguarde o resultado do teste; pode levar até um minuto.')
    root.after(150, poll_results)


def callback_error(_kind, _value, _trace):
    finish('Ocorreu um erro na janela. Feche, abra Conectar Gmail.cmd novamente e tente outra vez.')


root.report_callback_exception = callback_error
root.after(150, poll_results)
password.focus_set()
root.mainloop()
