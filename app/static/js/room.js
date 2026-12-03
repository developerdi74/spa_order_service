/* Клиентская логика страницы кабинета:
   - выбор товаров (несколько), счётчик количества
   - активация кнопки «Отправить» только при наличии выбранных
   - отправка через fetch (JSON) с фолбэком на обычную форму
*/
(function () {
  const form = document.getElementById("order-form");
  if (!form) return;

  const sendBtn = document.getElementById("send-btn");
  const countEl = document.getElementById("picked-count");
  const totalEl = document.getElementById("picked-total");
  const cards = Array.from(document.querySelectorAll(".product-card"));

  function priceOf(card) {
    const el = card.querySelector(".price");
    return parseFloat((el.textContent || "0").replace(/[^\d.]/g, "")) || 0;
  }

  function qtyOf(card) {
    const input = card.querySelector(".qty-input");
    const v = parseInt(input.value, 10);
    return isNaN(v) || v < 1 ? 1 : Math.min(v, 99);
  }

  function refresh() {
    let count = 0, total = 0;
    cards.forEach((card) => {
      const pick = card.querySelector(".pick");
      const qtyRow = card.querySelector(".qty-row");
      if (pick.checked) {
        card.classList.add("selected");
        qtyRow.hidden = false;
        count += qtyOf(card);
        total += qtyOf(card) * priceOf(card);
      } else {
        card.classList.remove("selected");
        qtyRow.hidden = true;
        card.querySelector(".qty-input").value = 1;
      }
    });
    sendBtn.disabled = count === 0;
    countEl.textContent = count === 0
      ? "Ничего не выбрано"
      : `Выбрано позиций: ${cards.filter(c => c.querySelector(".pick").checked).length} (всего ${count} шт.)`;
    totalEl.textContent = total > 0 ? `${total.toFixed(0).replace(/\.0$/, "")} ₽` : "";
  }

  cards.forEach((card) => {
    const pick = card.querySelector(".pick");
    // Клик по карточке переключает выбор (кроме кликов по qty-контролам)
    card.addEventListener("click", (e) => {
      // 1. Игнорируем клики по элементам управления, ссылкам и кнопкам
      if (e.target.closest(".qty-row") || e.target.closest("a") || e.target.closest("button")) {
        return;
      }

      // 2. Если клик был не по самому инпуту
      if (e.target !== pick) {
        // Проверяем, не был ли клик по <label>, связанному с этим инпутом.
        // Если да, браузер уже сам переключил чекбокс, и нам не нужно делать это повторно.
        const label = e.target.closest("label");
        const isNativeLabel = label && (label.control === pick || label.htmlFor === pick.id);
        
        if (!isNativeLabel) {
          pick.checked = !pick.checked;
        }
      }
      
      // 3. Обновляем состояние
      refresh();
    });
    pick.addEventListener("change", refresh);

    const qtyInput = card.querySelector(".qty-input");
    card.querySelectorAll(".qty-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        let q = qtyOf(card);
        q += btn.dataset.act === "plus" ? 1 : -1;
        if (q < 1) {
          // минус ниже 1 — снимаем выбор
          pick.checked = false;
          refresh();
          return;
        }
        qtyInput.value = Math.min(q, 99);
        refresh();
      });
    });
    qtyInput.addEventListener("input", refresh);
  });

  form.addEventListener("submit", async (e) => {
    if (sendBtn.disabled) { e.preventDefault(); return; }
    e.preventDefault();

    const items = [];
    const qtys = [];
    cards.forEach((card) => {
      const pick = card.querySelector(".pick");
      if (pick.checked) {
        items.push(pick.value);
        qtys.push(qtyOf(card));
      }
    });

    sendBtn.disabled = true;
    sendBtn.textContent = "Отправляем…";

    try {
      const resp = await fetch(form.action, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          items,
          qtys,
          comment: form.comment.value.trim(),
          phone: form.phone.value.trim(),
        }),
      });
      const data = await resp.json();
      if (data.ok) {
        window.location.href = `/room/${window.ROOM_NUMBER}/done?order_id=${data.order_id}`;
      } else {
        alert(data.error || "Не удалось отправить заказ");
        resetBtn();
      }
    } catch (err) {
      // Сетевая ошибка — фолбэк: обычная отправка формы
      form.removeEventListener("submit", arguments.callee);
      HTMLFormElement.prototype.submit.call(form);
    }

    function resetBtn() {
      sendBtn.textContent = "Отправить заказ";
      refresh();
    }
  });

  refresh();
})();
