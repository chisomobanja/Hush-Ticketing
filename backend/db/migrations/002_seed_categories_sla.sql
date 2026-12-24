INSERT INTO categories (name, description) VALUES
    ('Hardware', 'Laptops, monitors, printers, keyboards, and peripherals'),
    ('Software', 'Application installation, bugs, licenses, and OS issues'),
    ('Network', 'Wi-Fi, VPN, internet connectivity, and office network'),
    ('Access & Credentials', 'Password resets, account lockouts, and system permissions'),
    ('Other', 'General IT inquiries not covered above');

INSERT INTO sla_policies (priority, first_response_minutes, resolution_minutes) VALUES
    ('low', 480, 2880),
    ('medium', 240, 1440),
    ('high', 60, 480),
    ('critical', 15, 240);
