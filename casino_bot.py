import os
import sys
import time
import json
import random
import tempfile
import threading
import requests
import urllib3
import telebot
from telebot import types, apihelper

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
apihelper.READ_TIMEOUT = 60
apihelper.CONNECT_TIMEOUT = 60

TOKEN = os.environ.get('BOT_TOKEN')
CRYPTO_BOT_TOKEN = os.environ.get('CRYPTO_BOT_TOKEN', '')
CRYPTO_API_URL = 'https://pay.crypt.bot/api'

if not TOKEN:
    TOKEN = '8869716598:AAFvQW_AkossdH_KlF2KbG_6d-silPqIQhI'
    CRYPTO_BOT_TOKEN = '614947:AAZql0nGSqpnSb6r9MaBy6Bc5Nkk3JwJD5g'

bot = telebot.TeleBot(TOKEN)

CURRENCY = '$'
MIN_BET = 0.1
MIN_WITHDRAW = 1.3

ADMINS = ['8877892874', '8819414991']
ADMIN_GROUP_ID = -1004379118520

MAIN_IMAGE = 'https://i.ibb.co/B29Vdzyj/gpt-image-2-A-luxurious-casino-scene-set-in-the-elegant-city-of-Reno-or-a-similar-desert-lan-0.jpg'
GAMES_IMAGE = 'https://i.ibb.co/ZzXpc6v3/gpt-image-2-RD-casino-games-0.jpg'

users = {}
pending_deposits = {}
pending_withdrawals = {}

DATA_DIR = os.path.join(tempfile.gettempdir(), 'casino_bot_data')
DATA_FILE = os.path.join(DATA_DIR, 'casino.json')

try:
    os.makedirs(DATA_DIR, exist_ok=True)
except:
    pass

def load():
    global users
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                users = json.load(f)
    except:
        users = {}

def save():
    try:
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(users, f, ensure_ascii=False, indent=2)
    except:
        pass

def get_user(uid):
    uid = str(uid)
    if uid not in users:
        users[uid] = {
            'balance': 0.0, 'games': 0, 'wins': 0, 'losses': 0,
            'big_win': 0.0, 'waiting': None, 'temp': {}, 'banned': False,
            'total_deposits': 0.0, 'total_withdrawals': 0.0
        }
        save()
    return users[uid]

def curr():
    return '$'

def get_referral_reward():
    return 0.13

def is_admin(uid):
    return str(uid) in ADMINS

def send_to_admin_group(text):
    try:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('👑 Админ-панель', callback_data='admin_panel'))
        bot.send_message(ADMIN_GROUP_ID, text, reply_markup=kb)
    except:
        pass

def create_crypto_invoice(amount_usdt, user_id):
    try:
        headers = {'Crypto-Pay-API-Token': CRYPTO_BOT_TOKEN, 'Content-Type': 'application/json'}
        data = {'asset': 'USDT', 'amount': str(amount_usdt), 'description': f'Deposit user {user_id}', 'payload': str(user_id)}
        r = requests.post(f'{CRYPTO_API_URL}/createInvoice', headers=headers, json=data, timeout=30)
        if r.status_code == 200:
            result = r.json()
            if result.get('ok'):
                inv = result.get('result', {})
                return {'pay_url': inv.get('pay_url'), 'invoice_id': inv.get('invoice_id')}
        return {'error': 'API error'}
    except Exception as e:
        return {'error': str(e)}

def create_withdraw_check(amount_usdt, user_id):
    try:
        headers = {'Crypto-Pay-API-Token': CRYPTO_BOT_TOKEN, 'Content-Type': 'application/json'}
        data = {'asset': 'USDT', 'amount': str(amount_usdt), 'pin_to_user_id': int(user_id)}
        r = requests.post(f'{CRYPTO_API_URL}/createCheck', headers=headers, json=data, timeout=30)
        if r.status_code == 200:
            result = r.json()
            if result.get('ok'):
                check_data = result.get('result', {})
                check_id = check_data.get('check_id')
                check_url = check_data.get('bot_check_url', f"https://t.me/CryptoBot?start=check_{check_id}")
                return {'check_url': check_url, 'check_id': check_id}
        return {'error': 'Check creation failed'}
    except Exception as e:
        return {'error': str(e)}

def check_crypto_invoice(invoice_id):
    try:
        headers = {'Crypto-Pay-API-Token': CRYPTO_BOT_TOKEN, 'Content-Type': 'application/json'}
        data = {'invoice_id': invoice_id}
        r = requests.post(f'{CRYPTO_API_URL}/getInvoices', headers=headers, json=data, timeout=30)
        if r.status_code == 200:
            result = r.json()
            if result.get('ok'):
                items = result.get('result', {}).get('items', [])
                for inv in items:
                    if str(inv.get('invoice_id')) == str(invoice_id):
                        return {'status': inv.get('status'), 'data': inv}
        return {'status': 'error'}
    except:
        return {'status': 'error'}

def auto_check_payment(chat_id, user_id, invoice_id, amount_usdt, message_id=None):
    for _ in range(60):
        time.sleep(10)
        try:
            result = check_crypto_invoice(invoice_id)
            if result.get('status') == 'paid':
                user = get_user(user_id)
                amount_usdt = float(result.get('data', {}).get('amount', 0))
                user['balance'] += amount_usdt
                user['total_deposits'] = user.get('total_deposits', 0) + amount_usdt
                save()
                if user_id in pending_deposits:
                    del pending_deposits[user_id]
                kb = types.InlineKeyboardMarkup()
                kb.add(types.InlineKeyboardButton('🔙 В профиль', callback_data='menu_profile'))
                text = f'✅ ОПЛАТА ПОДТВЕРЖДЕНА!\n\n💰 +{amount_usdt:.2f} {curr()}\n📊 Баланс: {user["balance"]:.2f} {curr()}'
                try:
                    bot.edit_message_caption(caption=text, chat_id=chat_id, message_id=message_id, reply_markup=kb)
                except:
                    bot.send_message(chat_id, text, reply_markup=kb)
                send_to_admin_group(f'💰 ПОПОЛНЕНИЕ!\n👤 {user_id}\n💰 +{amount_usdt:.2f} USDT')
                return True
        except:
            continue
    return False

def game_buttons(name):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton('🔁 Играть еще', callback_data=f'continue_{name}'), types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    return kb

def back_to_games():
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    return kb

def main_menu():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton('🎮 Игры', callback_data='menu_games'), types.InlineKeyboardButton('👤 Профиль', callback_data='menu_profile'))
    kb.add(types.InlineKeyboardButton('🏆 Топ', callback_data='menu_top'), types.InlineKeyboardButton('📖 Правила', callback_data='menu_rules'))
    kb.add(types.InlineKeyboardButton('🆘 Поддержка', callback_data='menu_support'))
    return kb

def games_menu():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton('🎰 Слоты', callback_data='game_slots'), types.InlineKeyboardButton('🎲 Кубик', callback_data='game_dice'))
    kb.add(types.InlineKeyboardButton('🪙 Орел/Решка', callback_data='game_coin'), types.InlineKeyboardButton('🏀 Баскетбол', callback_data='game_basketball'))
    kb.add(types.InlineKeyboardButton('⚽ Футбол', callback_data='game_football'), types.InlineKeyboardButton('🎳 Боулинг', callback_data='game_bowling'))
    kb.add(types.InlineKeyboardButton('🎯 Угадай число', callback_data='game_guess'), types.InlineKeyboardButton('🏠 Главная', callback_data='menu_back'))
    return kb

def admin_panel():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton('👥 Список игроков', callback_data='admin_users'), types.InlineKeyboardButton('💰 Баланс CryptoBot', callback_data='admin_crypto_balance'))
    kb.add(types.InlineKeyboardButton('💳 Выводы', callback_data='admin_withdrawals'), types.InlineKeyboardButton('🔄 Обнулить балансы', callback_data='admin_reset'))
    kb.add(types.InlineKeyboardButton('🔍 Профиль по ID', callback_data='admin_profile'), types.InlineKeyboardButton('💵 Выдать деньги', callback_data='admin_give'))
    kb.add(types.InlineKeyboardButton('💸 Забрать деньги', callback_data='admin_take'), types.InlineKeyboardButton('🎯 Установить баланс', callback_data='admin_setbalance'))
    kb.add(types.InlineKeyboardButton('🚫 Забанить', callback_data='admin_ban'), types.InlineKeyboardButton('✅ Разбанить', callback_data='admin_unban'))
    kb.add(types.InlineKeyboardButton('❌ Закрыть панель', callback_data='admin_close'))
    return kb

def back_to_admin():
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К админ-панели', callback_data='admin_panel'))
    return kb

# АДМИН-ПАНЕЛЬ CALLBACKS
@bot.callback_query_handler(func=lambda c: c.data == 'admin_panel')
def show_admin_panel(call):
    if not is_admin(str(call.from_user.id)):
        bot.answer_callback_query(call.id, '❌ Нет прав!')
        return
    bot.edit_message_text('👑 АДМИН-ПАНЕЛЬ\n\nВыберите действие:', call.message.chat.id, call.message.message_id, reply_markup=admin_panel())

@bot.callback_query_handler(func=lambda c: c.data.startswith('admin_') and c.data != 'admin_panel')
def admin_callback(call):
    uid = str(call.from_user.id)
    if not is_admin(uid):
        bot.answer_callback_query(call.id, '❌ Нет прав!')
        return

    if call.data == 'admin_close':
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except:
            pass
        return

    if call.data == 'admin_users':
        if not users:
            bot.answer_callback_query(call.id, '📭 Пока нет игроков!')
            return
        text = '👥 СПИСОК ИГРОКОВ\n\n'
        for i, (uid, u) in enumerate(users.items(), 1):
            try:
                name = bot.get_chat(int(uid)).first_name or f'Игрок{i}'
            except:
                name = f'Игрок{i}'
            admin_mark = ' 👑' if is_admin(uid) else ''
            banned_mark = ' ⚠️' if u.get('banned') else ''
            text += f'{i}. {name}{admin_mark}{banned_mark}\n   ID: {uid}\n   💰 {u["balance"]:.2f} {curr()}\n   💳 Пополнено: {u.get("total_deposits", 0):.2f} USDT\n\n'
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        return

    if call.data == 'admin_crypto_balance':
        try:
            headers = {'Crypto-Pay-API-Token': CRYPTO_BOT_TOKEN, 'Content-Type': 'application/json'}
            r = requests.get(f'{CRYPTO_API_URL}/getBalance', headers=headers, timeout=30)
            if r.status_code == 200:
                data = r.json()
                if data.get('ok'):
                    balances = data.get('result', [])
                    text = '💰 БАЛАНС CRYPTOBOT\n\n'
                    for b in balances:
                        text += f'• {b.get("currency_code", "?")}: {b.get("available", "0")}\n'
                    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
                    return
        except:
            pass
        bot.answer_callback_query(call.id, '❌ Ошибка!')
        return

    if call.data == 'admin_withdrawals':
        if not pending_withdrawals:
            bot.answer_callback_query(call.id, '📭 Нет активных выводов!')
            return
        text = '💳 ЗАПРОСЫ НА ВЫВОД\n\n'
        for uid, data in pending_withdrawals.items():
            try:
                name = bot.get_chat(int(uid)).first_name or 'Игрок'
            except:
                name = 'Игрок'
            text += f'👤 {name} (ID: {uid})\n💰 {data["amount"]} USDT\n🆔 {data.get("check_id", "N/A")}\n\n'
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        return

    if call.data == 'admin_reset':
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('✅ Да, обнулить', callback_data='admin_reset_confirm'), types.InlineKeyboardButton('🔙 Отмена', callback_data='admin_panel'))
        bot.edit_message_text('⚠️ Обнулить балансы ВСЕХ игроков кроме админов?', call.message.chat.id, call.message.message_id, reply_markup=kb)
        return

    if call.data == 'admin_reset_confirm':
        count = 0
        for uid in users:
            if uid not in ADMINS:
                users[uid]['balance'] = 0.0
                users[uid]['big_win'] = 0.0
                count += 1
        save()
        bot.edit_message_text(f'✅ Баланс обнулен у {count} игроков!', call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        return

    if call.data == 'admin_profile':
        msg = bot.edit_message_text('🔍 Введите ID игрока:', call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        bot.register_next_step_handler(msg, process_admin_profile)
        return

    if call.data == 'admin_give':
        msg = bot.edit_message_text('💵 Введите ID и сумму:\nПример: 8877892874 10', call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        bot.register_next_step_handler(msg, process_admin_give)
        return

    if call.data == 'admin_take':
        msg = bot.edit_message_text('💸 Введите ID и сумму:\nПример: 8877892874 5', call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        bot.register_next_step_handler(msg, process_admin_take)
        return

    if call.data == 'admin_setbalance':
        msg = bot.edit_message_text('🎯 Введите ID и баланс:\nПример: 8877892874 100', call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        bot.register_next_step_handler(msg, process_admin_setbalance)
        return

    if call.data == 'admin_ban':
        msg = bot.edit_message_text('🚫 Введите ID для бана:', call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        bot.register_next_step_handler(msg, process_admin_ban)
        return

    if call.data == 'admin_unban':
        msg = bot.edit_message_text('✅ Введите ID для разбана:', call.message.chat.id, call.message.message_id, reply_markup=back_to_admin())
        bot.register_next_step_handler(msg, process_admin_unban)
        return

def process_admin_profile(message):
    try:
        target_id = str(message.text.strip())
        if target_id not in users:
            bot.send_message(message.chat.id, f'❌ Игрок {target_id} не найден!', reply_markup=admin_panel())
            return
        u = users[target_id]
        try:
            name = bot.get_chat(int(target_id)).first_name or 'Игрок'
        except:
            name = 'Игрок'
        admin_mark = ' 👑' if is_admin(target_id) else ''
        banned_mark = ' ⚠️ ЗАБАНЕН' if u.get('banned') else ''
        text = f'👤 ПРОФИЛЬ{admin_mark}{banned_mark}\n\n📛 {name}\n🆔 {target_id}\n💰 {u["balance"]:.2f} {curr()}\n🎮 Игр: {u["games"]}\n🏆 Побед: {u["wins"]}\n📉 Поражений: {u["losses"]}\n'
        if u['big_win'] > 0:
            text += f'🏅 Рекорд: {u["big_win"]:.2f} {curr()}\n'
        text += f'\n💰 Пополнено: {u.get("total_deposits", 0):.2f} USDT\n💳 Выведено: {u.get("total_withdrawals", 0):.2f} USDT\n👥 Рефералов: {len(u.get("referrals", []))}'
        bot.send_message(message.chat.id, text, reply_markup=back_to_admin())
    except:
        bot.send_message(message.chat.id, '❌ Ошибка!', reply_markup=admin_panel())

def process_admin_give(message):
    try:
        parts = message.text.strip().split()
        target_id = str(parts[0])
        amount = float(parts[1].replace(',', '.'))
        if target_id not in users:
            bot.send_message(message.chat.id, '❌ Игрок не найден!', reply_markup=admin_panel())
            return
        user = get_user(target_id)
        user['balance'] += amount
        save()
        try:
            name = bot.get_chat(int(target_id)).first_name
        except:
            name = target_id
        bot.send_message(message.chat.id, f'✅ Выдано {amount} {curr()} игроку {name}\n💰 Баланс: {user["balance"]:.2f} {curr()}', reply_markup=back_to_admin())
    except:
        bot.send_message(message.chat.id, '❌ Формат: ID сумма', reply_markup=admin_panel())

def process_admin_take(message):
    try:
        parts = message.text.strip().split()
        target_id = str(parts[0])
        amount = float(parts[1].replace(',', '.'))
        if target_id not in users:
            bot.send_message(message.chat.id, '❌ Игрок не найден!', reply_markup=admin_panel())
            return
        user = get_user(target_id)
        if amount > user['balance']:
            amount = user['balance']
        user['balance'] -= amount
        save()
        try:
            name = bot.get_chat(int(target_id)).first_name
        except:
            name = target_id
        bot.send_message(message.chat.id, f'✅ Списано {amount} {curr()} у {name}\n💰 Баланс: {user["balance"]:.2f} {curr()}', reply_markup=back_to_admin())
    except:
        bot.send_message(message.chat.id, '❌ Формат: ID сумма', reply_markup=admin_panel())

def process_admin_setbalance(message):
    try:
        parts = message.text.strip().split()
        target_id = str(parts[0])
        amount = float(parts[1].replace(',', '.'))
        if target_id not in users:
            bot.send_message(message.chat.id, '❌ Игрок не найден!', reply_markup=admin_panel())
            return
        user = get_user(target_id)
        old = user['balance']
        user['balance'] = amount
        save()
        try:
            name = bot.get_chat(int(target_id)).first_name
        except:
            name = target_id
        bot.send_message(message.chat.id, f'✅ Баланс {name} изменен!\n💰 Было: {old:.2f}\n💰 Стало: {user["balance"]:.2f} {curr()}', reply_markup=back_to_admin())
    except:
        bot.send_message(message.chat.id, '❌ Формат: ID баланс', reply_markup=admin_panel())

def process_admin_ban(message):
    try:
        target_id = str(message.text.strip())
        if target_id in ADMINS:
            bot.send_message(message.chat.id, '❌ Нельзя забанить админа!', reply_markup=admin_panel())
            return
        user = get_user(target_id)
        user['banned'] = True
        save()
        bot.send_message(message.chat.id, f'✅ {target_id} забанен!', reply_markup=back_to_admin())
    except:
        bot.send_message(message.chat.id, '❌ Ошибка!', reply_markup=admin_panel())

def process_admin_unban(message):
    try:
        target_id = str(message.text.strip())
        user = get_user(target_id)
        user['banned'] = False
        save()
        bot.send_message(message.chat.id, f'✅ {target_id} разбанен!', reply_markup=back_to_admin())
    except:
        bot.send_message(message.chat.id, '❌ Ошибка!', reply_markup=admin_panel())

# СТАРТ
@bot.message_handler(commands=['start'])
def start_cmd(message):
    uid = str(message.from_user.id)
    user = get_user(uid)
    if user.get('banned'):
        bot.send_message(message.chat.id, '❌ Вы забанены!')
        return
    parts = message.text.split()
    if len(parts) > 1 and parts[1].startswith('ref_'):
        ref_id = parts[1][4:]
        if ref_id != uid and ref_id in users:
            ref_user = users[ref_id]
            reward = get_referral_reward()
            ref_user['balance'] += reward
            ref_user.setdefault('referrals', []).append(uid)
            save()
    try:
        bot.send_photo(message.chat.id, MAIN_IMAGE, caption=f'🎰 ДОБРО ПОЖАЛОВАТЬ В RD КАЗИНО!\n\n💰 Баланс: {user["balance"]:.2f} {curr()}\n🎮 ИГРЫ ЖДУТ!\n\n💳 Пополни и выигрывай!\n\n🔥 Удачи! 🍀', reply_markup=main_menu())
    except:
        bot.send_message(message.chat.id, f'🎰 ДОБРО ПОЖАЛОВАТЬ В RD КАЗИНО!\n\n💰 Баланс: {user["balance"]:.2f} {curr()}', reply_markup=main_menu())

# МЕНЮ
@bot.callback_query_handler(func=lambda c: c.data.startswith('menu_'))
def menu_callback(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    if user.get('banned'):
        bot.answer_callback_query(call.id, '❌ Вы забанены!')
        return

    if call.data == 'menu_back':
        try:
            bot.edit_message_media(telebot.types.InputMediaPhoto(MAIN_IMAGE, caption=f'🎰 RD КАЗИНО\n\n💰 Баланс: {user["balance"]:.2f} {curr()}'), chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=main_menu())
        except:
            bot.send_message(call.message.chat.id, f'🎰 RD КАЗИНО\n💰 {user["balance"]:.2f} {curr()}', reply_markup=main_menu())
        return

    if call.data == 'menu_games':
        try:
            bot.edit_message_media(telebot.types.InputMediaPhoto(GAMES_IMAGE, caption='🎮 ВЫБЕРИ ИГРУ'), chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=games_menu())
        except:
            bot.send_message(call.message.chat.id, '🎮 ВЫБЕРИ ИГРУ', reply_markup=games_menu())
        return

    if call.data == 'menu_profile':
        text = f'👤 ПРОФИЛЬ\n\n💰 Баланс: {user["balance"]:.2f} {curr()}\n🎮 Игр: {user["games"]}\n🏆 Побед: {user["wins"]}\n📉 Поражений: {user["losses"]}\n'
        if user['big_win'] > 0:
            text += f'🏅 Рекорд: {user["big_win"]:.2f} {curr()}\n'
        text += f'\n💰 Пополнено: {user.get("total_deposits", 0):.2f} USDT\n💳 Выведено: {user.get("total_withdrawals", 0):.2f} USDT\n👥 Рефералов: {len(user.get("referrals", []))}'
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('💰 Пополнить', callback_data='menu_deposit'), types.InlineKeyboardButton('💳 Вывести', callback_data='menu_withdraw'))
        kb.add(types.InlineKeyboardButton('🔗 Реф. ссылка', callback_data='ref_link'), types.InlineKeyboardButton('🏠 Главная', callback_data='menu_back'))
        try:
            bot.edit_message_media(telebot.types.InputMediaPhoto(MAIN_IMAGE, caption=text), chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb)
        except:
            bot.send_message(call.message.chat.id, text, reply_markup=kb)
        return

    if call.data == 'menu_top':
        if not users:
            bot.answer_callback_query(call.id, 'Пока нет игроков!')
            return
        sorted_u = sorted(users.items(), key=lambda x: x[1]['balance'], reverse=True)[:10]
        text = '🏆 ТОП-10\n\n'
        for i, (uid, u) in enumerate(sorted_u, 1):
            try:
                name = bot.get_chat(int(uid)).first_name or f'Игрок{i}'
            except:
                name = f'Игрок{i}'
            medal = ['🥇', '🥈', '🥉', '']
            icon = medal[i-1] if i <= 3 else f'{i}.'
            text += f'{icon} {name[:15]} — 💰 {u["balance"]:.2f} {curr()}\n'
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_games'), types.InlineKeyboardButton('🏠 Главная', callback_data='menu_back'))
        try:
            bot.edit_message_media(telebot.types.InputMediaPhoto(MAIN_IMAGE, caption=text), chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb)
        except:
            bot.send_message(call.message.chat.id, text, reply_markup=kb)
        return

    if call.data == 'menu_rules':
        text = f'📖 ПРАВИЛА\n\n🎰 Слоты: 777=x15, 🍇🍇🍇=x3\n🎲 Кубик: чёт/нечет=x1.2, число=x2\n🪙 Орел/Решка: x1.5, лестница x10\n🏀 Баскетбол: попал=x1.5, промах=x1.25\n⚽ Футбол: попал=x1.5, мимо=x1.3\n🎳 Боулинг: страйк=x2, мимо=x1.3\n🎯 Угадай число: x3\n\n💰 Мин. ставка: {MIN_BET} {curr()}\n💳 Мин. вывод: {MIN_WITHDRAW} USDT\n⚠️ Вывод после пополнения!'
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_games'), types.InlineKeyboardButton('🏠 Главная', callback_data='menu_back'))
        try:
            bot.edit_message_media(telebot.types.InputMediaPhoto(MAIN_IMAGE, caption=text), chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb)
        except:
            bot.send_message(call.message.chat.id, text, reply_markup=kb)
        return

    if call.data == 'menu_deposit':
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(types.InlineKeyboardButton('0.1 USDT', callback_data='dep_0.1'), types.InlineKeyboardButton('0.5 USDT', callback_data='dep_0.5'))
        kb.add(types.InlineKeyboardButton('1 USDT', callback_data='dep_1'), types.InlineKeyboardButton('5 USDT', callback_data='dep_5'))
        kb.add(types.InlineKeyboardButton('10 USDT', callback_data='dep_10'), types.InlineKeyboardButton('25 USDT', callback_data='dep_25'))
        kb.add(types.InlineKeyboardButton('50 USDT', callback_data='dep_50'), types.InlineKeyboardButton('💲 Своя', callback_data='dep_custom'))
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_back'))
        bot.edit_message_caption(f'💰 ПОПОЛНЕНИЕ\n\nБаланс: {user["balance"]:.2f} {curr()}\nМин: 0.1 USDT\nОплата через @CryptoBot', chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb)
        return

    if call.data == 'menu_withdraw':
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_profile'))
        if user.get('total_deposits', 0) <= 0:
            kb2 = types.InlineKeyboardMarkup()
            kb2.add(types.InlineKeyboardButton('💰 Пополнить', callback_data='menu_deposit'), types.InlineKeyboardButton('🔙 Назад', callback_data='menu_profile'))
            bot.edit_message_caption('💳 ВЫВОД НЕДОСТУПЕН\n\n⚠️ Вы не пополняли баланс!\nСначала пополните счет.', chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb2)
            return
        text = f'💳 ВЫВОД (ЧЕК)\n\n💰 Баланс: {user["balance"]:.2f} {curr()}\n📋 Мин: {MIN_WITHDRAW} USDT\n💚 Без комиссии!\n\n✏️ Напишите сумму:'
        user['waiting'] = 'withdraw'
        save()
        bot.edit_message_caption(text, chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb)
        return

    if call.data == 'menu_support':
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_back'))
        bot.edit_message_caption('🆘 ПОДДЕРЖКА\n\nВопросы? Пишите: @RD_Adminka', chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb)
        return

# ПОПОЛНЕНИЕ
@bot.callback_query_handler(func=lambda c: c.data.startswith('dep_'))
def process_deposit(call):
    uid = str(call.from_user.id)
    if call.data == 'dep_custom':
        get_user(uid)['waiting'] = 'deposit_custom'
        save()
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_deposit'))
        bot.send_message(call.message.chat.id, '✏️ Введи сумму в USDT:', reply_markup=kb)
        return
    amount = float(call.data.split('_')[1])
    create_payment(call.message.chat.id, call.message.message_id, uid, amount)

def create_payment(chat_id, message_id, uid, amount_usdt):
    if amount_usdt < 0.1:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_deposit'))
        try:
            bot.edit_message_caption('❌ Мин: 0.1 USDT!', chat_id=chat_id, message_id=message_id, reply_markup=kb)
        except:
            pass
        return
    try:
        bot.edit_message_caption('⏳ Создаю счет...', chat_id=chat_id, message_id=message_id)
    except:
        pass
    invoice = create_crypto_invoice(amount_usdt, uid)
    if invoice and not invoice.get('error'):
        invoice_id = invoice.get('invoice_id')
        invoice_url = invoice.get('pay_url')
        pending_deposits[uid] = {'invoice_id': invoice_id, 'amount_usdt': amount_usdt, 'timestamp': time.time()}
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('💳 Оплатить', url=invoice_url))
        kb.add(types.InlineKeyboardButton('🔄 Проверить', callback_data=f'check_{invoice_id}'))
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_back'))
        text = f'💳 СЧЕТ СОЗДАН!\n\n💰 Сумма: {amount_usdt} USDT\nНажмите кнопку для оплаты'
        try:
            bot.edit_message_caption(text, chat_id=chat_id, message_id=message_id, reply_markup=kb)
        except:
            msg = bot.send_message(chat_id, text, reply_markup=kb)
            message_id = msg.message_id
        threading.Thread(target=auto_check_payment, args=(chat_id, uid, invoice_id, amount_usdt, message_id), daemon=True).start()
    else:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_deposit'))
        try:
            bot.edit_message_caption('❌ ОШИБКА! Попробуйте позже.', chat_id=chat_id, message_id=message_id, reply_markup=kb)
        except:
            pass

@bot.callback_query_handler(func=lambda c: c.data.startswith('check_'))
def check_payment(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    invoice_id = call.data.split('_')[1]
    result = check_crypto_invoice(invoice_id)
    if result.get('status') == 'paid':
        amount = float(result.get('data', {}).get('amount', 0))
        user['balance'] += amount
        user['total_deposits'] = user.get('total_deposits', 0) + amount
        save()
        if uid in pending_deposits:
            del pending_deposits[uid]
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔙 В профиль', callback_data='menu_profile'))
        bot.edit_message_caption(f'✅ ОПЛАЧЕНО!\n\n💰 +{amount:.2f} {curr()}\n📊 Баланс: {user["balance"]:.2f} {curr()}', chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=kb)
    else:
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('🔄 Проверить', callback_data=f'check_{invoice_id}'))
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_back'))
        bot.answer_callback_query(call.id, '⏳ Ожидание оплаты...')

# ИГРЫ
@bot.callback_query_handler(func=lambda c: c.data in ['game_slots', 'continue_slots'])
def game_slots(call):
    get_user(str(call.from_user.id))['waiting'] = 'slots_bet'
    save()
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    bot.send_message(call.message.chat.id, f'🎰 СЛОТЫ\n\n💰 Баланс: {get_user(str(call.from_user.id))["balance"]:.2f} {curr()}\nМин. ставка: {MIN_BET} {curr()}\n🏆 777=x15 | 🍇🍇🍇=x3\n\n✏️ Введите сумму ставки:', reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data in ['game_dice', 'continue_dice'])
def game_dice(call):
    get_user(str(call.from_user.id))['waiting'] = 'dice_bet'
    save()
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    bot.send_message(call.message.chat.id, f'🎲 КУБИК\n\n💰 Баланс: {get_user(str(call.from_user.id))["balance"]:.2f} {curr()}\nМин. ставка: {MIN_BET} {curr()}\nЧёт/Нечет=x1.2 | Число=x2\n\n✏️ Введите сумму ставки:', reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data in ['game_coin', 'continue_coin'])
def game_coin(call):
    get_user(str(call.from_user.id))['waiting'] = 'coin_bet'
    save()
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    bot.send_message(call.message.chat.id, f'🪙 ОРЕЛ/РЕШКА\n\n💰 Баланс: {get_user(str(call.from_user.id))["balance"]:.2f} {curr()}\nМин. ставка: {MIN_BET} {curr()}\nОрел/Решка=x1.5 | Лестница=x10\n\n✏️ Введите сумму ставки:', reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data in ['game_basketball', 'continue_basketball'])
def game_basketball(call):
    get_user(str(call.from_user.id))['waiting'] = 'basketball_bet'
    save()
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    bot.send_message(call.message.chat.id, f'🏀 БАСКЕТБОЛ\n\n💰 Баланс: {get_user(str(call.from_user.id))["balance"]:.2f} {curr()}\nМин. ставка: {MIN_BET} {curr()}\n\n✏️ Введите сумму ставки:', reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data in ['game_football', 'continue_football'])
def game_football(call):
    get_user(str(call.from_user.id))['waiting'] = 'football_bet'
    save()
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    bot.send_message(call.message.chat.id, f'⚽ ФУТБОЛ\n\n💰 Баланс: {get_user(str(call.from_user.id))["balance"]:.2f} {curr()}\nМин. ставка: {MIN_BET} {curr()}\n\n✏️ Введите сумму ставки:', reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data in ['game_bowling', 'continue_bowling'])
def game_bowling(call):
    get_user(str(call.from_user.id))['waiting'] = 'bowling_bet'
    save()
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    bot.send_message(call.message.chat.id, f'🎳 БОУЛИНГ\n\n💰 Баланс: {get_user(str(call.from_user.id))["balance"]:.2f} {curr()}\nМин. ставка: {MIN_BET} {curr()}\n\n✏️ Введите сумму ставки:', reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data in ['game_guess', 'continue_guess'])
def game_guess(call):
    get_user(str(call.from_user.id))['waiting'] = 'guess_bet'
    save()
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 К играм', callback_data='menu_games'))
    bot.send_message(call.message.chat.id, f'🎯 УГАДАЙ ЧИСЛО\n\n💰 Баланс: {get_user(str(call.from_user.id))["balance"]:.2f} {curr()}\nМин. ставка: {MIN_BET} {curr()}\nЧисло 1-100, 3 попытки, x3\n\n✏️ Введите сумму ставки:', reply_markup=kb)

# ОБРАБОТЧИК
@bot.message_handler(func=lambda m: True)
def main_handler(message):
    uid = str(message.from_user.id)
    user = get_user(uid)
    waiting = user.get('waiting')
    text = (message.text or '').strip()

    if waiting == 'deposit_custom':
        try:
            amount = float(text.replace(',', '.'))
            if amount < 0.1:
                bot.send_message(message.chat.id, '❌ Мин: 0.1 USDT!')
                return
            user['waiting'] = None
            save()
            create_payment(message.chat.id, None, uid, amount)
        except:
            bot.send_message(message.chat.id, '❌ Введи число!')
        return

    if waiting == 'withdraw':
        try:
            amount = float(text.replace(',', '.'))
            if user.get('total_deposits', 0) <= 0:
                kb = types.InlineKeyboardMarkup()
                kb.add(types.InlineKeyboardButton('💰 Пополнить', callback_data='menu_deposit'))
                bot.send_message(message.chat.id, '❌ Вывод недоступен! Сначала пополните баланс.', reply_markup=kb)
                user['waiting'] = None
                save()
                return
            if amount < MIN_WITHDRAW:
                bot.send_message(message.chat.id, f'❌ Мин. вывод: {MIN_WITHDRAW} USDT!')
                user['waiting'] = None
                save()
                return
            if amount > user['balance']:
                bot.send_message(message.chat.id, f'❌ Недостаточно средств! Баланс: {user["balance"]:.2f} {curr()}')
                user['waiting'] = None
                save()
                return
            user['balance'] -= amount
            user['total_withdrawals'] = user.get('total_withdrawals', 0) + amount
            user['waiting'] = None
            save()
            result = create_withdraw_check(amount, uid)
            if result and not result.get('error'):
                check_url = result.get('check_url')
                check_id = result.get('check_id')
                pending_withdrawals[uid] = {'check_id': check_id, 'amount': amount, 'check_url': check_url, 'timestamp': time.time()}
                save()
                kb = types.InlineKeyboardMarkup()
                kb.add(types.InlineKeyboardButton('💳 Активировать чек', url=check_url))
                kb.add(types.InlineKeyboardButton('🔙 В профиль', callback_data='menu_profile'))
                bot.send_message(message.chat.id, f'✅ ЧЕК СОЗДАН!\n\n💰 Сумма: {amount} USDT\n💚 Комиссия: 0\n📌 24 часа\n\n🔹 Нажмите "Активировать"\n🔹 Откроется @CryptoBot\n🔹 Нажмите Start', reply_markup=kb, disable_web_page_preview=True)
                send_to_admin_group(f'💳 ВЫВОД!\n👤 {uid}\n💰 {amount} USDT')
            else:
                user['balance'] += amount
                save()
                bot.send_message(message.chat.id, '❌ Ошибка создания чека.')
        except ValueError:
            bot.send_message(message.chat.id, '❌ Введите число!')
            user['waiting'] = None
            save()
        return

    # СЛОТЫ
    if waiting == 'slots_bet':
        try:
            bet = float(text.replace(',', '.'))
        except:
            bot.send_message(message.chat.id, '❌ Введи число!', reply_markup=back_to_games())
            return
        if bet < MIN_BET:
            bot.send_message(message.chat.id, f'❌ Мин. ставка: {MIN_BET} {curr()}!', reply_markup=back_to_games())
            return
        if bet > user['balance']:
            bot.send_message(message.chat.id, '❌ Недостаточно средств!', reply_markup=back_to_games())
            return
        user['balance'] -= bet
        user['games'] += 1
        user['waiting'] = None
        save()
        msg = bot.send_dice(message.chat.id, emoji='🎰')
        val = msg.dice.value
        time.sleep(4)
        if val == 64:
            win = bet * 15
            txt = "777 🔥"
        elif val == 43:
            win = bet * 3
            txt = "🍇🍇🍇"
        else:
            win = 0
            txt = ""
        if win > 0:
            user['balance'] += win
            user['wins'] += 1
            if win > user['big_win']:
                user['big_win'] = win
            result = f'🎉 {txt}!\n💰 +{win:.2f} {curr()}'
        else:
            user['losses'] += 1
            result = f'😔 Проигрыш!\n💸 -{bet:.2f} {curr()}'
        save()
        bot.send_message(message.chat.id, f'🎰 СЛОТЫ\n\n{result}\n📊 Баланс: {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('slots'))
        return

    # КУБИК
    if waiting == 'dice_bet':
        try:
            bet = float(text.replace(',', '.'))
        except:
            bot.send_message(message.chat.id, '❌ Введи число!', reply_markup=back_to_games())
            return
        if bet < MIN_BET:
            bot.send_message(message.chat.id, f'❌ Мин. ставка: {MIN_BET} {curr()}!', reply_markup=back_to_games())
            return
        if bet > user['balance']:
            bot.send_message(message.chat.id, '❌ Недостаточно средств!', reply_markup=back_to_games())
            return
        user['temp']['dice_bet'] = bet
        user['waiting'] = None
        save()
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(types.InlineKeyboardButton('Чёт', callback_data='dice_even'), types.InlineKeyboardButton('Нечет', callback_data='dice_odd'))
        kb.add(types.InlineKeyboardButton('Число', callback_data='dice_number'), types.InlineKeyboardButton('🔙 Назад', callback_data='menu_games'))
        bot.send_message(message.chat.id, f'🎲 КУБИК\n\n💰 Ставка: {bet:.2f} {curr()}\n\nВыберите вариант:', reply_markup=kb)
        return

    if waiting == 'dice_number':
        try:
            number = int(text)
        except:
            bot.send_message(message.chat.id, '❌ Введи число 1-6!', reply_markup=back_to_games())
            return
        if number < 1 or number > 6:
            bot.send_message(message.chat.id, '❌ 1-6!', reply_markup=back_to_games())
            return
        user['waiting'] = None
        msg = bot.send_dice(message.chat.id, emoji='🎲')
        dice = msg.dice.value
        time.sleep(4)
        if number == dice:
            win = MIN_BET * 2
            user['balance'] += win
            user['wins'] += 1
            if win > user['big_win']:
                user['big_win'] = win
            result = f'🎉 ПОБЕДА! +{win:.2f} {curr()} (x2)'
        else:
            user['losses'] += 1
            result = f'😔 Проигрыш! -{MIN_BET:.2f} {curr()}'
        save()
        bot.send_message(message.chat.id, f'🎲 КУБИК\n\n🎯 Выпало: {dice}\n📊 Ваше число: {number}\n\n{result}\n📊 Баланс: {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('dice'))
        return

    # ОРЕЛ/РЕШКА
    if waiting == 'coin_bet':
        try:
            bet = float(text.replace(',', '.'))
        except:
            bot.send_message(message.chat.id, '❌ Введи число!', reply_markup=back_to_games())
            return
        if bet < MIN_BET:
            bot.send_message(message.chat.id, f'❌ Мин. ставка: {MIN_BET} {curr()}!', reply_markup=back_to_games())
            return
        if bet > user['balance']:
            bot.send_message(message.chat.id, '❌ Недостаточно средств!', reply_markup=back_to_games())
            return
        user['temp']['coin_bet'] = bet
        user['waiting'] = None
        save()
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(types.InlineKeyboardButton('🦅 Орел', callback_data='coin_heads'), types.InlineKeyboardButton('👑 Решка', callback_data='coin_tails'))
        kb.add(types.InlineKeyboardButton('🪜 Лестница', callback_data='coin_ladder'), types.InlineKeyboardButton('🔙 Назад', callback_data='menu_games'))
        bot.send_message(message.chat.id, f'🪙 ОРЕЛ/РЕШКА\n\n💰 Ставка: {bet:.2f} {curr()}\n\nВыберите вариант:', reply_markup=kb)
        return

    # БАСКЕТБОЛ
    if waiting == 'basketball_bet':
        try:
            bet = float(text.replace(',', '.'))
        except:
            bot.send_message(message.chat.id, '❌ Введи число!', reply_markup=back_to_games())
            return
        if bet < MIN_BET:
            bot.send_message(message.chat.id, f'❌ Мин. ставка: {MIN_BET} {curr()}!', reply_markup=back_to_games())
            return
        if bet > user['balance']:
            bot.send_message(message.chat.id, '❌ Недостаточно средств!', reply_markup=back_to_games())
            return
        user['temp']['basketball_bet'] = bet
        user['waiting'] = None
        save()
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(types.InlineKeyboardButton('🎯 Попал (x1.5)', callback_data='basket_hit'), types.InlineKeyboardButton('💨 Промах (x1.25)', callback_data='basket_miss'))
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_games'))
        bot.send_message(message.chat.id, f'🏀 БАСКЕТБОЛ\n\n💰 Ставка: {bet:.2f} {curr()}\n\nВыберите исход:', reply_markup=kb)
        return

    # ФУТБОЛ
    if waiting == 'football_bet':
        try:
            bet = float(text.replace(',', '.'))
        except:
            bot.send_message(message.chat.id, '❌ Введи число!', reply_markup=back_to_games())
            return
        if bet < MIN_BET:
            bot.send_message(message.chat.id, f'❌ Мин. ставка: {MIN_BET} {curr()}!', reply_markup=back_to_games())
            return
        if bet > user['balance']:
            bot.send_message(message.chat.id, '❌ Недостаточно средств!', reply_markup=back_to_games())
            return
        user['temp']['football_bet'] = bet
        user['waiting'] = None
        save()
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(types.InlineKeyboardButton('🥅 Попал (x1.5)', callback_data='football_goal'), types.InlineKeyboardButton('💨 Мимо (x1.3)', callback_data='football_miss'))
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_games'))
        bot.send_message(message.chat.id, f'⚽ ФУТБОЛ\n\n💰 Ставка: {bet:.2f} {curr()}\n\nВыберите исход:', reply_markup=kb)
        return

    # БОУЛИНГ
    if waiting == 'bowling_bet':
        try:
            bet = float(text.replace(',', '.'))
        except:
            bot.send_message(message.chat.id, '❌ Введи число!', reply_markup=back_to_games())
            return
        if bet < MIN_BET:
            bot.send_message(message.chat.id, f'❌ Мин. ставка: {MIN_BET} {curr()}!', reply_markup=back_to_games())
            return
        if bet > user['balance']:
            bot.send_message(message.chat.id, '❌ Недостаточно средств!', reply_markup=back_to_games())
            return
        user['temp']['bowling_bet'] = bet
        user['waiting'] = None
        save()
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(types.InlineKeyboardButton('🎳 Страйк (x2)', callback_data='bowling_strike'), types.InlineKeyboardButton('💨 Мимо (x1.3)', callback_data='bowling_miss'))
        kb.add(types.InlineKeyboardButton('🔙 Назад', callback_data='menu_games'))
        bot.send_message(message.chat.id, f'🎳 БОУЛИНГ\n\n💰 Ставка: {bet:.2f} {curr()}\n\nВыберите исход:', reply_markup=kb)
        return

    # УГАДАЙ ЧИСЛО
    if waiting == 'guess_bet':
        try:
            bet = float(text.replace(',', '.'))
        except:
            bot.send_message(message.chat.id, '❌ Введи число!', reply_markup=back_to_games())
            return
        if bet < MIN_BET:
            bot.send_message(message.chat.id, f'❌ Мин. ставка: {MIN_BET} {curr()}!', reply_markup=back_to_games())
            return
        if bet > user['balance']:
            bot.send_message(message.chat.id, '❌ Недостаточно средств!', reply_markup=back_to_games())
            return
        user['balance'] -= bet
        user['games'] += 1
        secret = random.randint(1, 100)
        user['temp']['secret'] = secret
        user['temp']['attempts'] = 0
        user['temp']['max_attempts'] = 3
        user['temp']['history'] = []
        user['temp']['guess_bet'] = bet
        user['waiting'] = 'guess_num'
        save()
        bot.send_message(message.chat.id, f'🎯 УГАДАЙ ЧИСЛО\n\nЯ загадал число 1-100!\n3 попытки\n💰 Ставка: {bet:.2f} {curr()}\n🏆 Выигрыш: x3 = {bet*3:.2f} {curr()}\n\n✏️ Введи число:', reply_markup=back_to_games())
        return

    if waiting == 'guess_num':
        try:
            guess = int(text)
        except:
            bot.send_message(message.chat.id, '❌ Введи число!', reply_markup=back_to_games())
            return
        if guess < 1 or guess > 100:
            bot.send_message(message.chat.id, '❌ 1-100!', reply_markup=back_to_games())
            return
        secret = user['temp'].get('secret')
        bet = user['temp'].get('guess_bet', MIN_BET)
        attempts = user['temp'].get('attempts', 0) + 1
        max_att = user['temp'].get('max_attempts', 3)
        history = user['temp'].get('history', [])
        history.append(guess)
        user['temp']['attempts'] = attempts
        user['temp']['history'] = history
        save()
        if guess == secret:
            win = bet * 3
            user['balance'] += win
            user['wins'] += 1
            user['waiting'] = None
            if win > user['big_win']:
                user['big_win'] = win
            save()
            hist_text = ''.join([f"  {i}. {h} {'📈' if h < secret else '📉' if h > secret else '✅'}\n" for i, h in enumerate(history, 1)])
            bot.send_message(message.chat.id, f"🎉 ПОБЕДА!\n\n🔢 Число: {secret}\n📝 Попыток: {attempts}/{max_att}\n\n📋 История:\n{hist_text}\n💰 +{win:.2f} {curr()} (x3)\n📊 Баланс: {user['balance']:.2f} {curr()}", reply_markup=game_buttons('guess'))
            return
        if attempts >= max_att:
            user['losses'] += 1
            user['waiting'] = None
            save()
            hist_text = ''.join([f"  {i}. {h} {'📈' if h < secret else '📉'}\n" for i, h in enumerate(history, 1)])
            bot.send_message(message.chat.id, f"😔 Проиграл!\n\n🔢 Число: {secret}\n📝 Попыток: {attempts}/{max_att}\n\n📋 История:\n{hist_text}\n💸 -{bet:.2f} {curr()}\n📊 Баланс: {user['balance']:.2f} {curr()}", reply_markup=game_buttons('guess'))
            return
        hint = '📈 Бери больше!' if guess < secret else '📉 Бери меньше!'
        hist_text = ''.join([f"  {i}. {h} {'📈' if h < secret else '📉'}\n" for i, h in enumerate(history, 1)])
        bot.send_message(message.chat.id, f"❌ Не угадал!\n\n📋 Попытки:\n{hist_text}\n💡 {hint}\n📝 Осталось: {max_att - attempts}/{max_att}\n\n✏️ Попытка {attempts + 1}:", reply_markup=back_to_games())
        return

# CALLBACKS
@bot.callback_query_handler(func=lambda c: c.data.startswith('dice_'))
def dice_callback(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    choice = call.data.split('_')[1]
    bet = user['temp'].get('dice_bet', MIN_BET)
    if user['balance'] < bet:
        bot.answer_callback_query(call.id, '❌ Недостаточно средств!')
        return
    if choice == 'number':
        user['waiting'] = 'dice_number'
        save()
        bot.send_message(call.message.chat.id, '🎲 Выбери число 1-6:', reply_markup=back_to_games())
        return
    user['balance'] -= bet
    user['games'] += 1
    save()
    msg = bot.send_dice(call.message.chat.id, emoji='🎲')
    dice = msg.dice.value
    time.sleep(4)
    if (choice == 'even' and dice % 2 == 0) or (choice == 'odd' and dice % 2 != 0):
        win = bet * 1.2
        user['balance'] += win
        user['wins'] += 1
        if win > user['big_win']:
            user['big_win'] = win
        result = f'🎉 ПОБЕДА! +{win:.2f} {curr()} (x1.2)'
    else:
        user['losses'] += 1
        result = f'😔 Проигрыш! -{bet:.2f} {curr()}'
    save()
    bot.send_message(call.message.chat.id, f'🎲 КУБИК\n\n🎯 Выпало: {dice}\n{result}\n📊 Баланс: {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('dice'))

@bot.callback_query_handler(func=lambda c: c.data in ['coin_heads', 'coin_tails'])
def coin_callback(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    choice = 'heads' if call.data == 'coin_heads' else 'tails'
    bet = user['temp'].get('coin_bet', MIN_BET)
    if user['balance'] < bet:
        bot.answer_callback_query(call.id, '❌ Недостаточно средств!')
        return
    user['balance'] -= bet
    user['games'] += 1
    save()
    for msg_text in ['🪙 Подбрасываем...', '🪙 Крутится...', '🪙 Ещё...']:
        bot.send_message(call.message.chat.id, msg_text)
        time.sleep(0.8)
    coin = random.choice(['heads', 'tails'])
    if coin == choice:
        win = bet * 1.5
        user['balance'] += win
        user['wins'] += 1
        if win > user['big_win']:
            user['big_win'] = win
        result = f'🎉 ПОБЕДА! +{win:.2f} {curr()} (x1.5)'
    else:
        user['losses'] += 1
        result = f'😔 Проигрыш! -{bet:.2f} {curr()}'
    save()
    coin_text = "🦅 Орел" if coin == 'heads' else "👑 Решка"
    bot.send_message(call.message.chat.id, f'🪙 ОРЕЛ/РЕШКА\n\n🪙 Выпало: {coin_text}\n{result}\n📊 Баланс: {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('coin'))

@bot.callback_query_handler(func=lambda c: c.data == 'coin_ladder')
def ladder_start(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    bet = user['temp'].get('coin_bet', MIN_BET)
    if user['balance'] < bet:
        bot.answer_callback_query(call.id, '❌ Недостаточно средств!')
        return
    user['balance'] -= bet
    user['games'] += 1
    user['temp']['ladder_bet'] = bet
    user['temp']['ladder_level'] = 0
    user['temp']['ladder_multipliers'] = [1.2, 1.4, 1.8, 2.5, 4.0, 7.0, 10.0]
    save()
    show_ladder(call.message.chat.id, user, bet)

def show_ladder(chat_id, user, bet):
    level = user['temp'].get('ladder_level', 0)
    mults = user['temp'].get('ladder_multipliers', [1.2, 1.4, 1.8, 2.5, 4.0, 7.0, 10.0])
    cur = mults[level] if level < len(mults) else mults[-1]
    nxt = mults[level+1] if level+1 < len(mults) else cur
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(types.InlineKeyboardButton('🦅 Орел', callback_data='ladder_heads'), types.InlineKeyboardButton('👑 Решка', callback_data='ladder_tails'))
    kb.add(types.InlineKeyboardButton('💰 Забрать', callback_data='ladder_take'), types.InlineKeyboardButton('❌ Выйти', callback_data='menu_games'))
    bot.send_message(chat_id, f'🪜 ЛЕСТНИЦА - Ур.{level+1}\n\n📈 x{cur}\n💰 {bet*cur:.2f} {curr()}\n🎯 След: x{nxt}\n\nОрел или Решка?', reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith('ladder_'))
def ladder_play(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    choice = call.data.split('_')[1]
    bet = user['temp'].get('ladder_bet', MIN_BET)
    level = user['temp'].get('ladder_level', 0)
    mults = user['temp'].get('ladder_multipliers', [1.2, 1.4, 1.8, 2.5, 4.0, 7.0, 10.0])
    if choice == 'take':
        cur = mults[level] if level < len(mults) else mults[-1]
        win = bet * cur
        user['balance'] += win
        user['wins'] += 1
        if win > user['big_win']:
            user['big_win'] = win
        save()
        bot.send_message(call.message.chat.id, f'🪜 ЛЕСТНИЦА\n\n💰 Забрали!\nУр.{level+1}\nx{cur}\n🎉 +{win:.2f} {curr()}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('coin'))
        return
    if choice == 'exit':
        save()
        bot.send_message(call.message.chat.id, f'🪜 ЛЕСТНИЦА\n\n❌ Вышли\n💸 -{bet:.2f} {curr()}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('coin'))
        return
    user_choice = 'heads' if choice == 'heads' else 'tails'
    for msg_text in ['🪙 Подбрасываем...', '🪙 Крутится...', '🪙 Ещё...']:
        bot.send_message(call.message.chat.id, msg_text)
        time.sleep(0.8)
    coin = random.choice(['heads', 'tails'])
    if coin == user_choice:
        level += 1
        user['temp']['ladder_level'] = level
        save()
        coin_text = "🦅 Орел" if coin == 'heads' else "👑 Решка"
        if level >= len(mults):
            cur = mults[-1]
            win = bet * cur
            user['balance'] += win
            user['wins'] += 1
            if win > user['big_win']:
                user['big_win'] = win
            save()
            bot.send_message(call.message.chat.id, f'🪜 ЛЕСТНИЦА\n\n🪙 {coin_text}\n✅ Угадал!\n🏆 МАКС УРОВЕНЬ!\nx{cur}\n🎉 +{win:.2f} {curr()}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('coin'))
        else:
            cur = mults[level]
            nxt = mults[level+1] if level+1 < len(mults) else cur
            kb = types.InlineKeyboardMarkup(row_width=2)
            kb.add(types.InlineKeyboardButton('🦅 Орел', callback_data='ladder_heads'), types.InlineKeyboardButton('👑 Решка', callback_data='ladder_tails'))
            kb.add(types.InlineKeyboardButton('💰 Забрать', callback_data='ladder_take'), types.InlineKeyboardButton('❌ Выйти', callback_data='menu_games'))
            bot.send_message(call.message.chat.id, f'🪜 ЛЕСТНИЦА - Ур.{level+1}\n\n🪙 {coin_text}\n✅ Угадал!\n📈 x{cur}\n💰 {bet*cur:.2f} {curr()}\n🎯 След: x{nxt}\n\nПродолжить?', reply_markup=kb)
    else:
        user['losses'] += 1
        save()
        coin_text = "🦅 Орел" if coin == 'heads' else "👑 Решка"
        bot.send_message(call.message.chat.id, f'🪜 ЛЕСТНИЦА\n\n🪙 {coin_text}\n😔 Не угадал!\n💸 -{bet:.2f} {curr()}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('coin'))

@bot.callback_query_handler(func=lambda c: c.data.startswith('basket_'))
def basket_callback(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    choice = call.data.split('_')[1]
    bet = user['temp'].get('basketball_bet', MIN_BET)
    if user['balance'] < bet:
        bot.answer_callback_query(call.id, '❌ Недостаточно средств!')
        return
    user['balance'] -= bet
    user['games'] += 1
    save()
    msg = bot.send_dice(call.message.chat.id, emoji='🏀')
    val = msg.dice.value
    time.sleep(4)
    hit = val >= 4
    if choice == 'hit' and hit:
        win = bet * 1.5
        txt = f'🎯 Попадание! +{win:.2f} {curr()} (x1.5)'
    elif choice == 'miss' and not hit:
        win = bet * 1.25
        txt = f'💨 Промах! +{win:.2f} {curr()} (x1.25)'
    else:
        win = 0
        user['losses'] += 1
        txt = f'😔 Не угадал! -{bet:.2f} {curr()}'
        save()
        bot.send_message(call.message.chat.id, f'🏀 БАСКЕТБОЛ\n\n{"🎯 Попадание!" if hit else "💨 Промах!"}\n{txt}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('basketball'))
        return
    user['balance'] += win
    user['wins'] += 1
    if win > user['big_win']:
        user['big_win'] = win
    save()
    bot.send_message(call.message.chat.id, f'🏀 БАСКЕТБОЛ\n\n{"🎯 Попадание!" if hit else "💨 Промах!"}\n{txt}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('basketball'))

@bot.callback_query_handler(func=lambda c: c.data.startswith('football_'))
def football_callback(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    choice = call.data.split('_')[1]
    bet = user['temp'].get('football_bet', MIN_BET)
    if user['balance'] < bet:
        bot.answer_callback_query(call.id, '❌ Недостаточно средств!')
        return
    user['balance'] -= bet
    user['games'] += 1
    save()
    msg = bot.send_dice(call.message.chat.id, emoji='⚽')
    val = msg.dice.value
    time.sleep(4)
    goal = val >= 3
    if choice == 'goal' and goal:
        win = bet * 1.5
        txt = f'🥅 ГОООЛ! +{win:.2f} {curr()} (x1.5)'
    elif choice == 'miss' and not goal:
        win = bet * 1.3
        txt = f'💨 Мимо! +{win:.2f} {curr()} (x1.3)'
    else:
        win = 0
        user['losses'] += 1
        txt = f'😔 Не угадал! -{bet:.2f} {curr()}'
        save()
        bot.send_message(call.message.chat.id, f'⚽ ФУТБОЛ\n\n{"🥅 ГОООЛ!" if goal else "💨 Мимо!"}\n{txt}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('football'))
        return
    user['balance'] += win
    user['wins'] += 1
    if win > user['big_win']:
        user['big_win'] = win
    save()
    bot.send_message(call.message.chat.id, f'⚽ ФУТБОЛ\n\n{"🥅 ГОООЛ!" if goal else "💨 Мимо!"}\n{txt}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('football'))

@bot.callback_query_handler(func=lambda c: c.data.startswith('bowling_'))
def bowling_callback(call):
    uid = str(call.from_user.id)
    user = get_user(uid)
    choice = call.data.split('_')[1]
    bet = user['temp'].get('bowling_bet', MIN_BET)
    if user['balance'] < bet:
        bot.answer_callback_query(call.id, '❌ Недостаточно средств!')
        return
    user['balance'] -= bet
    user['games'] += 1
    save()
    msg = bot.send_dice(call.message.chat.id, emoji='🎳')
    val = msg.dice.value
    time.sleep(4)
    strike = val == 6
    if choice == 'strike' and strike:
        win = bet * 2
        txt = f'🎳 СТРАЙК! +{win:.2f} {curr()} (x2)'
    elif choice == 'miss' and not strike:
        win = bet * 1.3
        txt = f'💨 Мимо! +{win:.2f} {curr()} (x1.3)'
    else:
        win = 0
        user['losses'] += 1
        txt = f'😔 Не угадал! -{bet:.2f} {curr()}'
        save()
        bot.send_message(call.message.chat.id, f'🎳 БОУЛИНГ\n\n{"🎳 СТРАЙК!" if strike else "💨 Мимо!"}\n{txt}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('bowling'))
        return
    user['balance'] += win
    user['wins'] += 1
    if win > user['big_win']:
        user['big_win'] = win
    save()
    bot.send_message(call.message.chat.id, f'🎳 БОУЛИНГ\n\n{"🎳 СТРАЙК!" if strike else "💨 Мимо!"}\n{txt}\n📊 {user["balance"]:.2f} {curr()}', reply_markup=game_buttons('bowling'))

@bot.callback_query_handler(func=lambda c: c.data == 'ref_link')
def ref_link(call):
    uid = str(call.from_user.id)
    try:
        link = f"https://t.me/{bot.get_me().username}?start=ref_{uid}"
    except:
        link = "недоступна"
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('🔙 В профиль', callback_data='menu_profile'))
    bot.send_message(call.message.chat.id, f'🔗 Реф. ссылка:\n{link}\n\n💰 +{get_referral_reward():.2f} {curr()} за друга!', reply_markup=kb)

# ЗАПУСК
print('🚀 RD Casino Bot запускается...')
load()
print(f'✅ Игроков: {len(users)}')

while True:
    try:
        bot.remove_webhook()
        time.sleep(1)
        print('🤖 Подключаюсь к Telegram...')
        bot.infinity_polling(timeout=60, long_polling_timeout=60)
    except KeyboardInterrupt:
        print('\n👋 Бот остановлен.')
        sys.exit(0)
    except Exception as e:
        print(f'❌ Ошибка: {e}')
        time.sleep(10)
