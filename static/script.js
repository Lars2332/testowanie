/**
 * CieszynRP - Skrypt obsługi interfejsu Obywatela
 */

document.addEventListener('DOMContentLoaded', () => {
    
    // --- 1. AUTOMATYCZNE UKRYWANIE KOMUNIKATÓW (FLASH ALERTS) ---
    // Szukamy na stronie elementów powiadomień (jeśli pojawią się w login/register/index)
    const flashMessages = document.querySelectorAll('.flash-message, .alert');
    
    flashMessages.forEach(msg => {
        // Po 5 sekundach (5000ms) dodajemy płynne wygaszanie
        setTimeout(() => {
            msg.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
            msg.style.opacity = '0';
            msg.style.transform = 'translateY(-10px)';
            
            // Całkowite usunięcie z drzewa dokumentu po zakończeniu animacji
            setTimeout(() => {
                msg.remove();
            }, 500);
        }, 5000);
    });

    // --- 2. ZABEZPIECZENIE PRZED PODWÓJNYM WYSYŁANIEM FORMULARZY ---
    // Blokuje przyciski po kliknięciu, aby zapobiec wielokrotnym zapytaniom do SQL
    const forms = document.querySelectorAll('form');
    
    forms.forEach(form => {
        form.addEventListener('submit', () => {
            const submitButtons = form.querySelectorAll('button[type="submit"]');
            submitButtons.forEach(btn => {
                // Dodajemy lekkie opóźnienie, by formularz zdążył zebrać dane przed zablokowaniem
                setTimeout(() => {
                    btn.disabled = true;
                    btn.style.opacity = '0.6';
                    btn.style.cursor = 'not-allowed';
                    if(btn.innerText.trim() === "Mężczyzna" || btn.innerText.trim() === "Kobieta") {
                        btn.innerText = "Wybieranie...";
                    } else {
                        btn.innerText = "Przetwarzanie...";
                    }
                }, 50);
            });
        });
    });

    // --- 3. KLIMATYCZNY EASTER EGG W KONSOLI ---
    // Wyświetli się każdemu, kto kliknie F12 na Twojej stronie
    console.log(
        "%cCieszynRP", 
        "color: #3b82f6; font-size: 30px; font-weight: bold; text-shadow: 2px 2px 4px rgba(0,0,0,0.5);"
    );
    console.log(
        "%cWitaj w konsoli deweloperskiej! Kod strony jest bezpieczny, a baza SQL czuwa. Witamy w bezpiecznej strefie obywatela Cieszyna.", 
        "color: #94a3b8; font-size: 12px;"
    );
});