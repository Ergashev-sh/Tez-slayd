"""UZS manual payments, optional channel subscription, one-time free trial and broadcasts."""
import asyncio
import html
import json
import logging
import secrets

from aiogram import F
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

log = logging.getLogger("tez-slayd.manual-payments")


def calculate_discounted_price(amount: int, discount: int) -> int:
    """Use the same half-up integer rounding as the atomic balance deduction."""
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
        raise ValueError("Narx musbat butun son bo‘lishi kerak.")
    if isinstance(discount, bool) or not isinstance(discount, int) or not 0 <= discount <= 100:
        raise ValueError("Chegirma 0–100 oralig‘ida bo‘lishi kerak.")
    return (amount * (100 - discount) + 50) // 100


def approve_payment_transaction(conn, payment_id: str, admin_id: int) -> dict:
    """Approve one manual payment and apply its financial effect atomically."""
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    row = conn.execute(
        "SELECT telegram_id,amount,order_data,status FROM manual_payments WHERE payment_id=?",
        (payment_id,),
    ).fetchone()
    if not row or row["status"] != "pending_review":
        return {"ok": False, "reason": "not_pending"}

    try:
        order = json.loads(row["order_data"] or "{}")
        amount = int(row["amount"])
    except (TypeError, ValueError, json.JSONDecodeError):
        return {"ok": False, "reason": "invalid_payment"}
    if not isinstance(order, dict) or amount < 0:
        return {"ok": False, "reason": "invalid_payment"}

    action = order.get("action", "presentation")
    plan = None
    if action == "subscription":
        plan = conn.execute(
            "SELECT id,name,presentations,price FROM miniapp_subscription_plans "
            "WHERE id=? AND is_active=1",
            (order.get("plan_id"),),
        ).fetchone()
        if not plan or int(plan["price"]) != amount:
            return {"ok": False, "reason": "plan_price_changed"}

    cursor = conn.execute(
        "UPDATE manual_payments SET status='approved',reviewed_at=CURRENT_TIMESTAMP,reviewed_by=? "
        "WHERE payment_id=? AND status='pending_review'",
        (admin_id, payment_id),
    )
    if cursor.rowcount != 1:
        return {"ok": False, "reason": "not_pending"}

    if action in {"topup", "presentation"}:
        balance_cursor = conn.execute(
            "UPDATE users SET balance_uzs=COALESCE(balance_uzs,0)+? WHERE telegram_id=?",
            (amount, row["telegram_id"]),
        )
        if balance_cursor.rowcount != 1:
            raise RuntimeError("To‘lov foydalanuvchisi topilmadi; transaction bekor qilindi.")
        balance = conn.execute(
            "SELECT balance_uzs FROM users WHERE telegram_id=?",
            (row["telegram_id"],),
        ).fetchone()
        username = conn.execute(
            "SELECT username FROM users WHERE telegram_id=?",
            (row["telegram_id"],),
        ).fetchone()
        return {
            "ok": True,
            "action": action,
            "telegram_id": int(row["telegram_id"]),
            "amount": amount,
            "balance": int(balance["balance_uzs"] or 0),
            "username": username["username"] if username else None,
            "order": order,
        }

    if action == "subscription":
        conn.execute(
            "INSERT INTO miniapp_subscriptions(telegram_id,plan_id,started_at,expires_at,presentation_limit,used_count,status) "
            "VALUES (?,?,date('now'),date('now','+30 days'),?,0,'active') "
            "ON CONFLICT(telegram_id) DO UPDATE SET plan_id=excluded.plan_id,"
            "started_at=CASE WHEN miniapp_subscriptions.expires_at>date('now') "
            "THEN miniapp_subscriptions.started_at ELSE excluded.started_at END,"
            "expires_at=CASE WHEN miniapp_subscriptions.expires_at>date('now') "
            "THEN date(miniapp_subscriptions.expires_at,'+30 days') ELSE excluded.expires_at END,"
            "presentation_limit=excluded.presentation_limit,used_count=0,status='active'",
            (row["telegram_id"], order["plan_id"], plan["presentations"]),
        )
        return {
            "ok": True,
            "action": action,
            "telegram_id": int(row["telegram_id"]),
            "amount": amount,
            "plan": dict(plan),
            "order": order,
        }

    raise ValueError(f"Noma’lum manual payment action: {action}")


class PaymentForm(StatesGroup):
    receipt = State()
    topup_amount = State()
    support_message = State()


class AdminPaymentForm(StatesGroup):
    cardholder = State()
    card_number = State()
    channel = State()
    reject_reason = State()
    broadcast = State()
    support_reply = State()


async def all_required_channels_joined(bot, user_id: int, channels) -> tuple[bool, list[str]]:
    """Check every required channel without treating Telegram API failures as membership."""
    missing = []
    for channel in channels:
        try:
            member = await bot.get_chat_member(channel["chat_id"], user_id)
            status = getattr(member, "status", "")
            is_member = status in {"member", "administrator", "creator"} or (
                status == "restricted" and bool(getattr(member, "is_member", False))
            )
            if not is_member:
                missing.append(str(channel["title"]))
        except Exception:
            log.exception("Obuna holatini tekshirib bo‘lmadi: %s", channel["chat_id"])
            missing.append(str(channel["title"]))
    return not missing, missing


def install(app):
    dp = app.dp
    get_db = app.get_db
    is_admin = app.is_admin
    get_setting = app.get_setting
    set_setting = app.set_setting
    main_menu = app.main_menu
    archive_text = app.archive_text
    save_request = app.save_request
    PPTX_THEMES = app.PPTX_THEMES

    def admin_ids():
        ids = []
        if app.ADMIN_ID.isdigit():
            ids.append(int(app.ADMIN_ID))
        with get_db() as conn:
            rows = conn.execute("SELECT telegram_id FROM admins").fetchall()
        ids.extend(int(row["telegram_id"]) for row in rows if int(row["telegram_id"]) not in ids)
        return ids

    async def show_subscription_prompt(message, bot):
        with get_db() as conn:
            user = conn.execute(
                "SELECT free_trial_eligible, channel_prompt_skipped FROM users WHERE telegram_id=?",
                (message.from_user.id,),
            ).fetchone()
            channels = conn.execute(
                "SELECT id,chat_id,title,invite_url FROM subscription_channels "
                "WHERE is_active=1 ORDER BY id"
            ).fetchall()
        if not channels or not user or user["free_trial_eligible"] or user["channel_prompt_skipped"]:
            return False
        rows = [[InlineKeyboardButton(text=f"📢 Obuna: {row['title'][:32]}", url=row["invite_url"])]
                for row in channels]
        rows.extend([
            [InlineKeyboardButton(text="🔄 Obunani tekshirish", callback_data="channel:check")],
            [InlineKeyboardButton(text="⏭ O‘tkazib yuborish", callback_data="channel:skip")],
        ])
        await message.answer(
            "🎁 <b>BEPUL TAQDIMOT IMKONIYATI</b>\n\n"
            "Barcha ko‘rsatilgan kanallarga obuna bo‘lsangiz, bir martalik bepul taqdimot ochiladi. "
            "Obuna ixtiyoriy. O‘tkazib yuborsangiz, bepul imkoniyat berilmaydi, ammo pullik buyurtma berishingiz mumkin.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return True

    async def handle_mini_app_data(message, state):
        raw = message.web_app_data.data if message.web_app_data else ""
        if not raw or len(raw.encode("utf-8")) > 4096:
            await message.answer("Mini App ma’lumoti noto‘g‘ri yoki juda uzun. Qayta urinib ko‘ring.")
            return
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            await message.answer("Mini App yuborgan ma’lumotni o‘qib bo‘lmadi.")
            return
        if not isinstance(payload, dict) or payload.get("action") != "create_presentation":
            await message.answer("Mini App so‘rovi tanilmadi. Bosh menyudan qayta oching.")
            return
        count = payload.get("slide_count")
        if isinstance(count, bool) or not isinstance(count, int) or not 10 <= count <= 25:
            await message.answer("10 tadan 25 tagacha slayd tanlash mumkin.")
            return
        topic = payload.get("topic")
        author = payload.get("author", "")
        group = payload.get("group", "")
        kind = payload.get("design_type", "simple")
        if not isinstance(topic, str) or len(topic.strip()) < 3 or len(topic.strip()) > 1000:
            await message.answer("Mavzu 3–1000 belgi oralig‘ida bo‘lishi kerak.")
            return
        if not isinstance(author, str) or not isinstance(group, str):
            await message.answer("Muallif yoki guruh ma’lumoti noto‘g‘ri.")
            return
        author, group, topic = author.strip() or None, group.strip() or None, topic.strip()
        if kind == "simple":
            theme = payload.get("theme_code")
            if not isinstance(theme, str) or theme not in PPTX_THEMES:
                await message.answer("Tanlangan dizayn topilmadi. Katalogni yangilang.")
                return
            template_code = "standard"
            template_name = "Standart · " + PPTX_THEMES[theme][0]
            template_id = None
        elif kind == "pptx":
            template_id = payload.get("template_id")
            if isinstance(template_id, bool) or not isinstance(template_id, int) or template_id < 1:
                await message.answer("PowerPoint shabloni tanlanmagan.")
                return
            with get_db() as conn:
                row = conn.execute(
                    "SELECT id,name FROM presentation_templates WHERE id=? AND is_active=1",
                    (template_id,),
                ).fetchone()
            if not row:
                await message.answer("Tanlangan PowerPoint shabloni faol emas.")
                return
            template_code, template_name, theme = f"uploaded_{template_id}", row["name"], None
        else:
            await message.answer("Dizayn turi noto‘g‘ri.")
            return

        with get_db() as conn:
            active = conn.execute(
                "SELECT id FROM presentation_requests WHERE telegram_id=? "
                "AND status IN ('pending','processing') ORDER BY id DESC LIMIT 1",
                (message.from_user.id,),
            ).fetchone()
            user = conn.execute(
                "SELECT free_trial_eligible,free_trial_used,balance_uzs,is_blocked FROM users WHERE telegram_id=?",
                (message.from_user.id,),
            ).fetchone()
            pending_payment = conn.execute(
                "SELECT payment_id,amount,status FROM manual_payments WHERE telegram_id=? "
                "AND status IN ('waiting_receipt','pending_review') ORDER BY created_at DESC LIMIT 1",
                (message.from_user.id,),
            ).fetchone()
            subscription = conn.execute(
                "SELECT s.presentation_limit,s.used_count,p.discount,p.max_slides "
                "FROM miniapp_subscriptions s JOIN miniapp_subscription_plans p ON p.id=s.plan_id "
                "WHERE s.telegram_id=? AND s.status='active' AND s.expires_at>=date('now') "
                "ORDER BY s.started_at DESC LIMIT 1",
                (message.from_user.id,),
            ).fetchone()
        if user and bool(user["is_blocked"]):
            await message.answer("Hisobingiz administrator tomonidan vaqtincha bloklangan.")
            return
        if active:
            await message.answer(f"Avvalgi buyurtmangiz #{active['id']} hali yakunlanmagan.")
            return
        if subscription and count > int(subscription["max_slides"] or 25):
            await message.answer(
                f"Sizning tarifingiz ko‘pi bilan {int(subscription['max_slides'])} ta slaydni qo‘llaydi. "
                "Slayd sonini kamaytiring yoki boshqa tarif tanlang."
            )
            return
        if pending_payment:
            if pending_payment["status"] == "pending_review":
                await message.answer(
                    f"To‘lovingiz <code>{pending_payment['payment_id']}</code> admin tekshiruvida. "
                    "Natijani kuting, yangi buyurtma ochilmadi."
                )
            else:
                await state.clear()
                await state.set_state(PaymentForm.receipt)
                await state.update_data(payment_id=pending_payment["payment_id"])
                await message.answer(
                    f"Sizda <code>{pending_payment['payment_id']}</code> raqamli to‘lov cheki kutilmoqda. "
                    f"Summa: <b>{int(pending_payment['amount']):,} so‘m</b>. "
                    "Avval shu to‘lov chekini foto sifatida yuboring."
                )
            return

        order = {
            "slide_count": count, "design_type": kind, "template_code": template_code,
            "template_name": template_name, "theme_code": theme, "topic": topic,
            "author": author, "group": group, "template_id": template_id,
        }
        if user and user["free_trial_eligible"] and not user["free_trial_used"]:
            # Free-trial usage is consumed atomically with request creation.
            await state.clear()
            await state.update_data(submission_source="mini_app", **order)
            await save_request(message, state, author, message.from_user.id,
                               message.from_user.username, message.bot, group)
            await archive_text(message.bot, "reports",
                f"🎁 BEPUL TAQDIMOT\nFoydalanuvchi ID: {message.from_user.id}\nMavzu: {topic}\nSlaydlar: {count}")
            return

        with get_db() as conn:
            mini_settings = {r["key"]: r["value"] for r in conn.execute(
                "SELECT key,value FROM miniapp_settings"
            ).fetchall()}
            base_slides = int(mini_settings.get("base_slides", 10))
            base_price = int(mini_settings.get("base_price", 4000))
            increment = int(mini_settings.get("increment_price", 500))
            amount = base_price + max(0, count - base_slides) * increment
            charge = amount
            use_subscription_slot = False
            if subscription and int(subscription["used_count"] or 0) < int(subscription["presentation_limit"] or 0):
                charge = 0
                use_subscription_slot = True
            elif subscription:
                charge = calculate_discounted_price(amount, int(subscription["discount"]))
            current_balance = int(user["balance_uzs"] or 0) if user else 0
            paid_from_balance = current_balance >= charge

        if not paid_from_balance:
            await state.clear()
            await message.answer(
                f"💳 <b>Balansingiz yetarli emas.</b>\n\n"
                f"Taqdimot narxi: <b>{charge:,} so‘m</b>\n"
                f"Joriy balans: <b>{current_balance:,} so‘m</b>\n"
                f"Yetishmaydi: <b>{max(0, charge-current_balance):,} so‘m</b>\n\n"
                "Avval balansingizni to‘ldiring. To‘lov admin tomonidan tasdiqlangach, "
                "Mini App’dan taqdimot buyurtmasini qayta yuboring.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(
                        text="💳 Balansni to‘ldirish",
                        url="https://t.me/TezSlayd_roBot?start=topup",
                    )
                ]]),
            )
            return

        await state.clear()
        await state.update_data(submission_source="mini_app", **order)
        if use_subscription_slot:
            await message.answer("🎟 Obuna limitingizdan bitta taqdimot ishlatiladi. Taqdimot tayyorlanmoqda.")
        else:
            await message.answer(
                f"✅ Buyurtmangiz qabul qilindi. Taqdimot narxi: {charge:,} so‘m. "
                "To‘lov buyurtma yaratilganda balansdan bir marta yechiladi."
            )
        await save_request(message, state, author, message.from_user.id,
                           message.from_user.username, message.bot, group)
        return

    @dp.message(PaymentForm.receipt, F.photo)
    async def receive_receipt(message, state, bot):
        data = await state.get_data()
        payment_id = data.get("payment_id")
        photo_id = message.photo[-1].file_id
        with get_db() as conn:
            row = conn.execute(
                "SELECT amount,order_data,status FROM manual_payments "
                "WHERE payment_id=? AND telegram_id=?",
                (payment_id, message.from_user.id),
            ).fetchone()
            if not row or row["status"] != "waiting_receipt":
                row = None
            else:
                conn.execute(
                    "UPDATE manual_payments SET status='pending_review',receipt_file_id=? "
                    "WHERE payment_id=? AND status='waiting_receipt'",
                    (photo_id, payment_id),
                )
        if not row:
            await message.answer("To‘lov buyurtmasi topilmadi yoki chek avval yuborilgan.")
            return

        try:
            order = json.loads(row["order_data"] or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            order = {}
        delivered = 0
        for admin_id in admin_ids():
            try:
                await bot.send_message(
                    admin_id,
                    "🧾 <b>YANGI TO‘LOV CHEKI</b>\n"
                    f"ID: <code>{html.escape(str(payment_id))}</code>\n"
                    f"Foydalanuvchi: <code>{message.from_user.id}</code>\n"
                    f"Summa: <b>{int(row['amount']):,} so‘m</b>\n"
                    f"Amal: {html.escape(str(order.get('action', 'topup')))}",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(
                            text="✅ Tasdiqlash",
                            callback_data=f"payadmin:approve:{payment_id}",
                        ),
                        InlineKeyboardButton(
                            text="❌ Rad etish",
                            callback_data=f"payadmin:reject:{payment_id}",
                        ),
                    ]]),
                )
                await bot.copy_message(admin_id, message.chat.id, message.message_id)
                delivered += 1
            except Exception:
                log.exception("To‘lov cheki admin %s ga yuborilmadi", admin_id)

        if not delivered:
            with get_db() as conn:
                conn.execute(
                    "UPDATE manual_payments SET status='waiting_receipt',receipt_file_id=NULL "
                    "WHERE payment_id=? AND status='pending_review'",
                    (payment_id,),
                )
            await message.answer(
                "⚠️ Chek administratorlarga yetkazilmadi. Iltimos, birozdan keyin qayta yuboring."
            )
            return

        await state.clear()
        await message.answer(
            "✅ Chekingiz administratorlarga yuborildi. Tasdiqlangach balansingiz yoki obunangiz faollashadi."
        )

    @dp.callback_query(F.data.startswith("payadmin:"))
    async def review_payment(callback, state, bot):
        if not is_admin(callback.from_user.id):
            await callback.answer("Ruxsat yo‘q.", show_alert=True)
            return
        parts = callback.data.split(":", 2)
        if len(parts) != 3:
            await callback.answer("To‘lov identifikatori noto‘g‘ri.", show_alert=True)
            return
        action, payment_id = parts[1], parts[2]

        if action == "reject":
            with get_db() as conn:
                row = conn.execute(
                    "SELECT 1 FROM manual_payments WHERE payment_id=? AND status='pending_review'",
                    (payment_id,),
                ).fetchone()
            if not row:
                await callback.answer("To‘lov topilmadi yoki avval ko‘rib chiqilgan.", show_alert=True)
                return
            await callback.answer()
            await state.set_state(AdminPaymentForm.reject_reason)
            await state.update_data(reject_payment_id=payment_id)
            await callback.message.answer(
                f"<code>{html.escape(payment_id)}</code> to‘lovini rad etish sababini yuboring."
            )
            return

        if action != "approve":
            await callback.answer("Noma’lum amal.", show_alert=True)
            return

        with get_db() as conn:
            result = approve_payment_transaction(conn, payment_id, callback.from_user.id)
        if not result["ok"]:
            if result["reason"] == "plan_price_changed":
                await callback.answer(
                    "Tarif narxi o‘zgargan. To‘lov tasdiqlanmadi; tarifni tekshirib, qayta urinib ko‘ring.",
                    show_alert=True,
                )
            else:
                await callback.answer("Chek topilmadi yoki avval ko‘rib chiqilgan.", show_alert=True)
            return

        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await callback.answer("To‘lov tasdiqlandi.")
        telegram_id = result["telegram_id"]
        if result["action"] == "topup":
            user_message = (
                f"✅ Balansingiz to‘ldirildi: {result['amount']:,} so‘m. "
                f"Joriy balans: {result['balance']:,} so‘m."
            )
            report = (
                f"BALANS TO‘LDIRILDI\nID: {payment_id}\nTelegram ID: {telegram_id}\n"
                f"Summa: {result['amount']:,} so‘m"
            )
        elif result["action"] == "subscription":
            plan = result["plan"]
            user_message = (
                f"✅ {plan['name']} obunasi 30 kunga faollashtirildi. "
                f"Limit: {plan['presentations']} ta taqdimot."
            )
            report = (
                f"OBUNA FAOLLASHTIRILDI\nID: {payment_id}\nTelegram ID: {telegram_id}\n"
                f"Tarif: {plan['name']}\nSumma: {result['amount']:,} so‘m"
            )
        else:
            user_message = (
                f"✅ To‘lov balansingizga qo‘shildi: {result['amount']:,} so‘m. "
                f"Joriy balans: {result['balance']:,} so‘m. Mini App orqali taqdimot buyurtma qilishingiz mumkin."
            )
            report = (
                f"TO‘LOV BALANSGA QO‘SHILDI\nID: {payment_id}\nTelegram ID: {telegram_id}\n"
                f"Summa: {result['amount']:,} so‘m"
            )

        try:
            await bot.send_message(telegram_id, user_message)
        except Exception:
            log.exception("Tasdiqlangan to‘lov haqida foydalanuvchiga xabar yuborilmadi: %s", payment_id)
        await archive_text(bot, "reports", report)

    @dp.message(AdminPaymentForm.reject_reason, F.text)
    async def reject_reason(message, state, bot):
        if not is_admin(message.from_user.id):
            await state.clear()
            return
        data = await state.get_data()
        payment_id = data.get("reject_payment_id")
        reason = message.text.strip()
        if len(reason) < 4 or len(reason) > 500:
            await message.answer("Rad etish sababi 4–500 belgi oralig‘ida bo‘lsin.")
            return
        with get_db() as conn:
            row = conn.execute(
                "SELECT telegram_id,amount FROM manual_payments WHERE payment_id=? AND status='pending_review'",
                (payment_id,),
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE manual_payments SET status='rejected',rejection_reason=?,reviewed_at=CURRENT_TIMESTAMP,reviewed_by=? "
                    "WHERE payment_id=? AND status='pending_review'",
                    (reason, message.from_user.id, payment_id),
                )
        await state.clear()
        if not row:
            await message.answer("To‘lov topilmadi yoki allaqachon ko‘rib chiqilgan.")
            return
        await bot.send_message(
            row["telegram_id"],
            f"❌ <b>TO‘LOV RAD ETILDI</b>\nSumma: {int(row['amount']):,} so‘m\n"
            f"Sabab: {html.escape(reason)}\n\nAgar muammo yoki savolingiz bo‘lsa, supportga yozing.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="🆘 Supportga yozish", callback_data=f"support:payment:{payment_id}")
            ]]),
        )
        await message.answer("To‘lov rad etildi. Sabab foydalanuvchiga yuborildi.")
        await archive_text(bot, "reports",
            f"❌ TO‘LOV RAD ETILDI\nID: {payment_id}\nFoydalanuvchi: {row['telegram_id']}\n"
            f"Summa: {int(row['amount']):,} so‘m\nAdmin: {message.from_user.id}\nSabab: {reason}")



    @dp.callback_query(F.data.startswith("support:payment:"))
    async def start_payment_support(callback, state):
        payment_id = callback.data.rsplit(":", 1)[-1]
        with get_db() as conn:
            payment = conn.execute(
                "SELECT payment_id FROM manual_payments WHERE payment_id=? AND telegram_id=?",
                (payment_id, callback.from_user.id),
            ).fetchone()
        if not payment:
            await callback.answer("To‘lov ma’lumoti topilmadi.", show_alert=True)
            return
        await state.clear()
        await state.set_state(PaymentForm.support_message)
        await state.update_data(support_payment_id=payment_id)
        await callback.answer()
        await callback.message.answer(
            "🆘 <b>SUPPORT XIZMATI</b>\n\nMuammoingizni bitta xabar qilib yozing yoki rasm bilan yuboring. "
            "Xabaringiz administratorlarga yetkaziladi.\n\nBekor qilish: /cancel"
        )

    @dp.callback_query(F.data == "support:general")
    async def start_general_support(callback, state):
        await state.clear()
        await state.set_state(PaymentForm.support_message)
        await state.update_data(support_payment_id=None)
        await callback.answer()
        await callback.message.answer(
            "🆘 <b>YORDAM XIZMATI</b>\n\n"
            "Savol yoki muammoingizni yozing, rasm yoki fayl ham yuborishingiz mumkin. "
            "Murojaatingiz administratorlarga yetkaziladi.\n\nBekor qilish: /cancel"
        )

    @dp.message(PaymentForm.support_message)
    async def send_payment_support(message, state, bot):
        data = await state.get_data()
        payment_id = data.get("support_payment_id")
        payment_line = (
            f"To‘lov ID: <code>{html.escape(str(payment_id))}</code>\n"
            if payment_id else "Murojaat turi: umumiy yordam\n"
        )
        user_line = (
            "🆘 <b>SUPPORT MUROJAATI</b>\n"
            + payment_line
            + f"Foydalanuvchi: <code>{message.from_user.id}</code>\n"
            f"Ism: {html.escape(message.from_user.full_name)}\n"
            f"Username: @{html.escape(message.from_user.username or 'yo‘q')}"
        )
        delivered = 0
        for admin_id in admin_ids():
            try:
                await bot.send_message(
                    admin_id,
                    user_line,
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(
                            text="✉️ Javob berish",
                            callback_data=f"support:reply:{message.from_user.id}",
                        )
                    ]]),
                )
                await bot.copy_message(admin_id, message.chat.id, message.message_id)
                delivered += 1
            except Exception:
                log.exception("Support murojaati admin %s ga yuborilmadi", admin_id)
        await state.clear()
        if delivered:
            await message.answer("✅ Murojaatingiz supportga yuborildi. Administrator javobini shu bot orqali olasiz.")
        else:
            await message.answer("⚠️ Hozircha supportga yetkazib bo‘lmadi. Keyinroq qayta urinib ko‘ring.")

    @dp.callback_query(F.data.startswith("support:reply:"))
    async def start_support_reply(callback, state):
        if not is_admin(callback.from_user.id):
            await callback.answer("Ruxsat yo‘q.", show_alert=True)
            return
        try:
            target_id = int(callback.data.rsplit(":", 1)[1])
        except (TypeError, ValueError):
            await callback.answer("Foydalanuvchi identifikatori noto‘g‘ri.", show_alert=True)
            return
        await state.clear()
        await state.set_state(AdminPaymentForm.support_reply)
        await state.update_data(support_reply_user_id=target_id)
        await callback.answer()
        await callback.message.answer(
            f"<code>{target_id}</code> foydalanuvchiga yuboriladigan javobni yozing. Bekor qilish: /cancel"
        )

    @dp.message(AdminPaymentForm.support_reply, F.text)
    async def send_support_reply(message, state, bot):
        if not is_admin(message.from_user.id):
            await state.clear()
            return
        data = await state.get_data()
        target_id = data.get("support_reply_user_id")
        text = message.text.strip()
        if not target_id or not text or len(text) > 4000:
            await message.answer("Javob matni 1–4 000 belgi oralig‘ida bo‘lsin.")
            return
        try:
            await bot.send_message(
                int(target_id),
                "📩 <b>ADMINISTRATOR JAVOBI</b>\n\n" + html.escape(text),
            )
        except Exception:
            log.exception("Support javobi foydalanuvchiga yuborilmadi: %s", target_id)
            await message.answer("⚠️ Javob yuborilmadi. Foydalanuvchi botni bloklagan bo‘lishi mumkin.")
            return
        await state.clear()
        await message.answer("✅ Javob foydalanuvchiga yuborildi.")

    @dp.callback_query(F.data == "channel:check")
    async def check_channel_subscription(callback, bot):
        with get_db() as conn:
            user = conn.execute(
                "SELECT free_trial_eligible,free_trial_used,is_blocked FROM users WHERE telegram_id=?",
                (callback.from_user.id,),
            ).fetchone()
            channels = conn.execute(
                "SELECT chat_id,title FROM subscription_channels WHERE is_active=1 ORDER BY id"
            ).fetchall()
        if not user or bool(user["is_blocked"]):
            await callback.answer("Hisob topilmadi yoki bloklangan.", show_alert=True)
            return
        if int(user["free_trial_used"] or 0):
            await callback.answer("Bepul imkoniyat avval ishlatilgan.", show_alert=True)
            return
        if not channels:
            await callback.answer("Hozircha tekshiriladigan kanal yo‘q.", show_alert=True)
            return
        joined, missing = await all_required_channels_joined(bot, callback.from_user.id, channels)
        if not joined:
            names = ", ".join(missing[:3])
            await callback.answer(
                "Hamma kanallarga obuna bo‘ling: " + names,
                show_alert=True,
            )
            return
        with get_db() as conn:
            conn.execute(
                "UPDATE users SET free_trial_eligible=1,channel_prompt_skipped=0 "
                "WHERE telegram_id=? AND free_trial_used=0 AND COALESCE(is_blocked,0)=0",
                (callback.from_user.id,),
            )
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await callback.answer("Obuna tasdiqlandi!")
        await callback.message.answer(
            "🎁 <b>BEPUL TAQDIMOT OCHILDI!</b>\n\n"
            "Barcha kanallarga obuna bo‘lganingiz tasdiqlandi. Siz bir marta bepul taqdimot yaratishingiz mumkin.",
            reply_markup=main_menu(callback.from_user.id),
        )

    @dp.callback_query(F.data == "channel:skip")
    async def skip_channel_subscription(callback):
        with get_db() as conn:
            conn.execute(
                "UPDATE users SET channel_prompt_skipped=1 "
                "WHERE telegram_id=? AND COALESCE(free_trial_used,0)=0",
                (callback.from_user.id,),
            )
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await callback.answer("O‘tkazib yuborildi.")
        await callback.message.answer(
            "Pullik taqdimot yaratishingiz mumkin. Balansni to‘ldirib, Mini App orqali buyurtma bering.",
            reply_markup=main_menu(callback.from_user.id),
        )

    @dp.callback_query(F.data.startswith("paysettings:"))
    async def payment_settings(callback, state):
        if not is_admin(callback.from_user.id):
            await callback.answer("Ruxsat yo‘q.", show_alert=True)
            return
        action = callback.data.split(":", 1)[1]
        if action == "home":
            with get_db() as conn:
                holder = get_setting(conn, "payment_cardholder") or "Kiritilmagan"
                card = get_setting(conn, "payment_card_number") or "Kiritilmagan"
            await callback.answer()
            await callback.message.answer(
                "💳 <b>TO‘LOV REKVIZITLARI</b>\n"
                f"Karta egasi: <b>{html.escape(holder)}</b>\nKarta: <code>{html.escape(card)}</code>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="👤 Ism-familiyani o‘zgartirish", callback_data="paysettings:holder")],
                    [InlineKeyboardButton(text="💳 Karta raqamini o‘zgartirish", callback_data="paysettings:card")],
                    [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="admin:home")],
                ]),
            )
        elif action == "holder":
            await callback.answer()
            await state.set_state(AdminPaymentForm.cardholder)
            await callback.message.answer("👤 Karta egasining ism-familiyasini yuboring.")
        elif action == "card":
            await callback.answer()
            await state.set_state(AdminPaymentForm.card_number)
            await callback.message.answer("💳 16 yoki 20 raqamli karta raqamini yuboring.")

    @dp.callback_query(F.data.startswith("channelsadmin:"))
    async def channels_admin(callback, state):
        if not is_admin(callback.from_user.id):
            await callback.answer("Ruxsat yo‘q.", show_alert=True)
            return
        action = callback.data.split(":", 1)[1]
        if action == "home":
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT id,title,chat_id FROM subscription_channels WHERE is_active=1 ORDER BY id"
                ).fetchall()
            buttons = [[InlineKeyboardButton(text=f"🗑 {r['title'][:35]}",
                                             callback_data=f"channelsadmin:del:{r['id']}")] for r in rows]
            buttons.append([InlineKeyboardButton(text="➕ Kanal qo‘shish", callback_data="channelsadmin:add")])
            buttons.append([InlineKeyboardButton(text="⬅️ Admin panel", callback_data="admin:home")])
            text = "\n".join(f"• {html.escape(r['title'])} — <code>{html.escape(r['chat_id'])}</code>" for r in rows)
            await callback.answer()
            await callback.message.answer(
                "📢 <b>OBUNA KANALLARI</b>\n\n" + (text or "Hozircha kanal yo‘q.") +
                "\n\nQo‘shish uchun @username | https://t.me/kanal yuboring. Bot kanal administratori bo‘lishi shart.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            )
        elif action == "add":
            await callback.answer()
            await state.set_state(AdminPaymentForm.channel)
            await callback.message.answer("📢 Kanal ma’lumotini yuboring: <code>@username | https://t.me/kanal</code>")
        elif action.startswith("del:"):
            channel_id = int(action.split(":", 1)[1])
            with get_db() as conn:
                conn.execute("DELETE FROM subscription_channels WHERE id=?", (channel_id,))
            await callback.answer("Kanal o‘chirildi.", show_alert=True)

    @dp.callback_query(F.data == "broadcast:start")
    async def broadcast_start(callback, state):
        if not is_admin(callback.from_user.id):
            await callback.answer("Ruxsat yo‘q.", show_alert=True)
            return
        await callback.answer()
        await state.set_state(AdminPaymentForm.broadcast)
        await callback.message.answer("📨 Barcha foydalanuvchilarga yuboriladigan matn yoki rasmni izohi bilan yuboring. /cancel — bekor qilish.")

    @dp.message(AdminPaymentForm.cardholder, F.text)
    async def set_holder(message, state):
        if not is_admin(message.from_user.id):
            await state.clear()
            return
        value = message.text.strip()
        if len(value) < 3 or len(value) > 100:
            await message.answer("Ism-familiya 3–100 belgi bo‘lsin.")
            return
        with get_db() as conn:
            set_setting(conn, "payment_cardholder", value)
        await state.clear()
        await message.answer("Karta egasining ism-familiyasi saqlandi.")

    @dp.message(AdminPaymentForm.card_number, F.text)
    async def set_card(message, state):
        if not is_admin(message.from_user.id):
            await state.clear()
            return
        digits = "".join(ch for ch in message.text if ch.isdigit())
        if len(digits) not in (16, 20):
            await message.answer("Karta raqami 16 yoki 20 raqam bo‘lishi kerak.")
            return
        value = " ".join(digits[i:i+4] for i in range(0, len(digits), 4))
        with get_db() as conn:
            set_setting(conn, "payment_card_number", value)
        await state.clear()
        await message.answer("Karta raqami saqlandi.")

    @dp.message(AdminPaymentForm.channel, F.text)
    async def add_channel(message, state, bot):
        if not is_admin(message.from_user.id):
            await state.clear()
            return
        parts = [p.strip() for p in message.text.split("|", 1)]
        if len(parts) != 2 or not parts[1].startswith("https://t.me/"):
            await message.answer("Format: @username | https://t.me/kanal")
            return
        try:
            chat = await bot.get_chat(parts[0])
            bot_user = await bot.get_me()
            member = await bot.get_chat_member(chat.id, bot_user.id)
            if member.status not in ("administrator", "creator"):
                raise ValueError("Bot kanal administratori emas.")
        except Exception as exc:
            await message.answer("Kanal tekshirilmadi. Botni admin qiling va qayta yuboring. " + html.escape(str(exc)[:150]))
            return
        with get_db() as conn:
            conn.execute(
                "INSERT INTO subscription_channels(chat_id,title,invite_url) VALUES (?,?,?) "
                "ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title,invite_url=excluded.invite_url,is_active=1",
                (str(chat.id), chat.title or chat.username or parts[0], parts[1]),
            )
        await state.clear()
        await message.answer("Kanal muvaffaqiyatli qo‘shildi.")

    @dp.message(AdminPaymentForm.broadcast)
    async def broadcast(message, state, bot):
        if not is_admin(message.from_user.id):
            await state.clear()
            return
        with get_db() as conn:
            users = conn.execute("SELECT telegram_id FROM users ORDER BY telegram_id").fetchall()
        sent = failed = 0
        for user in users:
            try:
                await bot.copy_message(
                    chat_id=user["telegram_id"],
                    from_chat_id=message.chat.id,
                    message_id=message.message_id,
                )
                sent += 1
                await asyncio.sleep(0.05)
            except Exception:
                failed += 1
        await state.clear()
        await message.answer(
            "📨 <b>OMMAVIY XABAR YAKUNLANDI</b>\n"
            f"Jami: {len(users)}\nYetkazildi: {sent}\nYetkazilmadi: {failed}"
        )
        await archive_text(bot, "reports",
            f"📨 OMMAVIY XABAR\nAdmin: {message.from_user.id}\nJami: {len(users)}\nYetkazildi: {sent}\nYetkazilmadi: {failed}")

    app.handle_mini_app_data = handle_mini_app_data
    app.show_subscription_prompt = show_subscription_prompt
