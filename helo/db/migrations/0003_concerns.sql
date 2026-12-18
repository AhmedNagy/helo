-- Who a letter concerns (R6) can be chosen and corrected, and the change is kept like any other (R21).

ALTER TABLE changes DROP CONSTRAINT changes_field_check;
ALTER TABLE changes ADD CONSTRAINT changes_field_check
  CHECK (field IN ('title', 'arrival_date', 'served_date', 'done', 'answer', 'concerns'));

CREATE INDEX documents_concerns ON documents (household_id, concerns);
