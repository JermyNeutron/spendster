import sys
import time
import csv
import os
import warnings

sys.path.append('.')

from functions.create_csv import create_csv
from base_parser import get_all_lines, detect_institution
import claude_functions.chase_cc
import claude_functions.chase_checking
import claude_functions.chase_united
import claude_functions.sfcu_cc
import claude_functions.synchrony_cc
# import paypal_credit  # uncomment when you build this parser


PARSERS = {
    "chase_cc":       claude_functions.chase_cc.parse,
    "chase_checking": claude_functions.chase_checking.parse,
    "chase_united":   claude_functions.chase_united.parse,
    "sfcu_cc":        claude_functions.sfcu_cc.parse,
    "synchrony_cc":   claude_functions.synchrony_cc.parse,
    # "paypal_credit":  paypal_credit.parse,
}


# PDF file drag and drop prompt.
def pdf_drag_drop(hints_enabled: bool) -> str:
    input_pdflink = input('\nDrag and drop file here: ')
    # Clean input
    if input_pdflink.lower() == 'q':  # Exit
        return False
    elif input_pdflink.lower() == 'test':
        return 'TEST'
    else:
        pdflink_pos = input_pdflink.lower().find("c")
        if input_pdflink.lower().endswith('\n'):
            pdflink_strstart = input_pdflink[pdflink_pos:-1]
        elif input_pdflink.lower().endswith('\''):
            pdflink_strstart = input_pdflink[pdflink_pos:-1]
        else:
            pdflink_strstart = input_pdflink[pdflink_pos:]
        pdflink = pdflink_strstart.replace('\"', '')
        hints_enabled and print(f"\nHINT: You provided: {pdflink}")
        return pdflink


# PDF location verification and script execution.
def main(default_test: bool, default_hints_enabled: bool) -> None:
    print('HINT: Enter \'q\' to quickly end this program!\n')
    test = default_test
    hints_enabled = default_hints_enabled
    while True:
        pdflink = pdf_drag_drop(hints_enabled)
        if pdflink == False:
            break
        elif pdflink == 'TEST':
            test = hints_enabled = True
            hints_enabled and print("CONSOLE: Test mode enabled!\n")
            continue
        try:
            # Extract text and detect institution
            lines = get_all_lines(pdflink)
            institution_key = detect_institution(lines)

            hints_enabled and print(f"\nHINT: Detected institution key: {institution_key}")

            parser_fn = PARSERS.get(institution_key)
            if parser_fn is None:
                print(f'Institution or statement not supported (key: {institution_key}).')
                print("Please add a parser and fingerprint for this institution.")
                continue

            # Run the parser and get a unified result
            result = parser_fn(lines)

            hints_enabled and print(f"HINT: Period: {result.period}")
            hints_enabled and print(f"HINT: Balance: {result.balance}")
            hints_enabled and print(f"HINT: Transactions found: {len(result.transactions)}")

            # Write temp preview CSV — open temp/temp.csv to see what's about to be pasted
            os.makedirs('temp', exist_ok=True)
            with open('temp/temp.csv', 'w', newline='') as f:
                csv.writer(f).writerows(result.to_csv_rows())

            # Write CSV using your existing function
            create_csv(test, hints_enabled, result.to_csv_rows())

            hints_enabled and print(f"HINT: program resetting...")
            time.sleep(2)

        except FileNotFoundError as e:
            print(f'File not found. {e}. Try again.')
        except Exception as e:
            print(f'Error processing file: {e}. Try again.')


if __name__ == '__main__':
    default_test = False
    default_hints_enabled = True
    main(default_test, default_hints_enabled)


'''
Commit Comments:
-

'''