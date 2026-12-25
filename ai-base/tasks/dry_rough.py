"""The rough C of the pretend old program shopcalc.exe, as Ghidra would show it (for tasks/dry_ghidra.py), one text per function. It is real C: the test compiles it when a compiler is there.
The same program in Python is tasks/dry_shopcalc.py. If you change one, change the other."""
from __future__ import annotations

import re

SOURCE = r'''
int is_digit(char param_1) {
  return ('/' < param_1) && (param_1 < ':');
}
//#
char * skip_spaces(char *param_1) {
  for (; (*param_1 == ' ') || (*param_1 == '\t'); param_1 = param_1 + 1) {
  }
  return param_1;
}
//#
int text_len(char *param_1) {
  int iVar1;

  iVar1 = 0;
  while (param_1[iVar1] != '\0') {
    iVar1 = iVar1 + 1;
  }
  return iVar1;
}
//#
char to_lower_char(char param_1) {
  if (('@' < param_1) && (param_1 < '[')) {
    return (char)(param_1 + ' ');
  }
  return param_1;
}
//#
int same_text(char *param_1,char *param_2) {
  while ((*param_1 != '\0') && (to_lower_char(*param_1) == to_lower_char(*param_2))) {
    param_1 = param_1 + 1;
    param_2 = param_2 + 1;
  }
  return to_lower_char(*param_1) == to_lower_char(*param_2);
}
//#
int parse_uint(char *param_1) {
  int iVar1;

  param_1 = skip_spaces(param_1);
  if (!is_digit(*param_1)) {
    return -1;
  }
  iVar1 = 0;
  while (is_digit(*param_1)) {
    iVar1 = iVar1 * 10 + (*param_1 - '0');
    if (1000000 < iVar1) {
      iVar1 = 1000000;
    }
    param_1 = param_1 + 1;
  }
  return iVar1;
}
//#
int parse_money(char *param_1) {
  int iVar1;

  iVar1 = parse_uint(param_1);
  if (iVar1 < 0) {
    return -1;
  }
  iVar1 = iVar1 * 100;
  param_1 = skip_spaces(param_1);
  while (is_digit(*param_1)) {
    param_1 = param_1 + 1;
  }
  if ((*param_1 == '.') && (is_digit(param_1[1]))) {
    iVar1 = iVar1 + (param_1[1] - '0') * 10;
    if (is_digit(param_1[2])) {
      iVar1 = iVar1 + (param_1[2] - '0');
    }
  }
  return iVar1;
}
//#
int parse_percent(char *param_1) {
  int iVar1;

  /* 7.25 -> 725, never more than 100 percent */
  iVar1 = parse_money(param_1);
  return min_int(iVar1,10000);
}
//#
longlong div_round(longlong param_1,longlong param_2) {
  if (param_1 < 0) {
    return -((param_2 / 2 - param_1) / param_2);
  }
  return (param_1 + param_2 / 2) / param_2;
}
//#
int min_int(int param_1,int param_2) {
  if (param_2 < param_1) {
    param_1 = param_2;
  }
  return param_1;
}
//#
int max_int(int param_1,int param_2) {
  if (param_1 < param_2) {
    param_1 = param_2;
  }
  return param_1;
}
//#
int clamp_int(int param_1,int param_2,int param_3) {
  return max_int(param_2,min_int(param_1,param_3));
}
//#
longlong line_total(int param_1,int param_2) {
  return (longlong)param_1 * (longlong)clamp_int(param_2,0,10000);
}
//#
int qty_discount_bp(int param_1) {
  if (99 < param_1) {
    return 1000;
  }
  if (49 < param_1) {
    return 750;
  }
  if (9 < param_1) {
    return 300;
  }
  return 0;
}
//#
longlong apply_discount(longlong param_1,int param_2) {
  return param_1 - div_round(param_1 * param_2,10000);
}
//#
int member_bp(char *param_1) {
  if (same_text(param_1,"gold")) {
    return 1000;
  }
  if (same_text(param_1,"silver")) {
    return 500;
  }
  if (same_text(param_1,"bronze")) {
    return 250;
  }
  return 0;
}
//#
longlong coupon_value(char *param_1,longlong param_2) {
  longlong lVar1;

  if (same_text(param_1,"TENOFF")) {
    return (4999 < param_2) ? 1000 : 0;
  }
  if (same_text(param_1,"HALFUP")) {
    lVar1 = div_round(param_2,2);
    if (2500 < lVar1) {
      lVar1 = 2500;
    }
    return lVar1;
  }
  if ((same_text(param_1,"LUCKY7")) && (699 < param_2) && (param_2 % 7 == 0)) {
    return 700;
  }
  return 0;
}
//#
int tax_rate_bp(char *param_1) {
  if (same_text(param_1,"CA")) {
    return 725;
  }
  if (same_text(param_1,"NY")) {
    return 400;
  }
  if (same_text(param_1,"TX")) {
    return 625;
  }
  if (same_text(param_1,"DE")) {
    return 1900;
  }
  if (same_text(param_1,"UK")) {
    return 2000;
  }
  return 0;
}
//#
longlong add_tax(longlong param_1,int param_2) {
  return param_1 + div_round(param_1 * param_2,10000);
}
//#
longlong round_cash(longlong param_1) {
  longlong lVar1;

  lVar1 = param_1 % 5;
  if (lVar1 < 3) {
    return param_1 - lVar1;
  }
  return (param_1 - lVar1) + 5;
}
//#
longlong shipping_cost(int param_1,int param_2) {
  int iVar1;
  longlong lVar2;

  if (param_2 == 1) {
    lVar2 = 450;
  }
  else if (param_2 == 2) {
    lVar2 = 790;
  }
  else if (param_2 == 3) {
    lVar2 = 1490;
  }
  else {
    lVar2 = 2490;
    param_2 = 4;
  }
  iVar1 = (param_1 + 499) / 500;
  if (1 < iVar1) {
    lVar2 = lVar2 + (longlong)((iVar1 - 1) * 120 * param_2);
  }
  if (20000 < param_1) {
    lVar2 = lVar2 + 1500;
  }
  return lVar2;
}
//#
int volume_weight(int param_1,int param_2,int param_3) {
  longlong lVar1;

  /* centimetres in, grams out */
  lVar1 = ((longlong)param_1 * param_2 * param_3) / 5;
  if (1000000 < lVar1) {
    lVar1 = 1000000;
  }
  return (int)lVar1;
}
//#
short parse_width(char *param_1) {
  short sVar1;

  param_1 = skip_spaces(param_1);
  sVar1 = 0;
  while (is_digit(*param_1)) {
    sVar1 = (short)(sVar1 * 10 + (*param_1 - '0'));
    param_1 = param_1 + 1;
  }
  if (sVar1 < 24) {
    sVar1 = 24;
  }
  if (60 < sVar1) {
    sVar1 = 60;
  }
  return sVar1 & 0xfffe;
}
//#
void format_money(char *param_1,longlong param_2) {
  int iVar1;
  int iVar2;
  char local_38 [32];

  if (param_2 < 0) {
    *param_1 = '-';
    param_1 = param_1 + 1;
    param_2 = -param_2;
  }
  sprintf(local_38,"%lld",param_2 / 100);
  iVar2 = text_len(local_38);
  for (iVar1 = 0; iVar1 < iVar2; iVar1 = iVar1 + 1) {
    *param_1 = local_38[iVar1];
    param_1 = param_1 + 1;
    if (((iVar2 - iVar1) - 1 != 0) && (((iVar2 - iVar1) - 1) % 3 == 0)) {
      *param_1 = ',';
      param_1 = param_1 + 1;
    }
  }
  sprintf(param_1,".%02d",(int)(param_2 % 100));
}
//#
void pad_left(char *param_1,char *param_2,int param_3) {
  int iVar1;

  iVar1 = param_3 - text_len(param_2);
  while (0 < iVar1) {
    *param_1 = ' ';
    param_1 = param_1 + 1;
    iVar1 = iVar1 + -1;
  }
  sprintf(param_1,"%s",param_2);
}
//#
void pad_right(char *param_1,char *param_2,int param_3) {
  int iVar1;

  /* longer texts are cut */
  for (iVar1 = 0; iVar1 < param_3; iVar1 = iVar1 + 1) {
    if (*param_2 == '\0') {
      param_1[iVar1] = ' ';
    }
    else {
      param_1[iVar1] = *param_2;
      param_2 = param_2 + 1;
    }
  }
  param_1[iVar1] = '\0';
}
//#
void print_rule(char param_1,int param_2) {
  for (; 0 < param_2; param_2 = param_2 + -1) {
    putchar((int)param_1);
  }
  putchar(10);
}
//#
void print_center(char *param_1,int param_2) {
  int iVar1;

  for (iVar1 = (param_2 - text_len(param_1)) / 2; 0 < iVar1; iVar1 = iVar1 + -1) {
    putchar(0x20);
  }
  printf("%s\n",param_1);
}
//#
void print_total(char *param_1,longlong param_2,int param_3) {
  char local_a8 [32];
  char local_88 [32];
  char local_68 [72];

  format_money(local_a8,param_2);
  pad_left(local_88,local_a8,12);
  pad_right(local_68,param_1,param_3 + -12);
  printf("%s%s\n",local_68,local_88);
}
//#
void print_item(char *param_1,int param_2,longlong param_3,int param_4) {
  char local_58 [64];

  sprintf(local_58,"%d x %.30s",param_2,param_1);
  print_total(local_58,param_3,param_4);
}
//#
int text_checksum(char *param_1) {
  int iVar1;

  iVar1 = 17;
  for (; *param_1 != '\0'; param_1 = param_1 + 1) {
    iVar1 = (iVar1 * 31 + (uint)(byte)*param_1) % 9973;
  }
  return iVar1;
}
//#
int receipt_number(longlong param_1,int param_2,int param_3) {
  return (int)((param_1 + param_2 * 37 + param_3) % 90000) + 10000;
}
//#
longlong loyalty_points(longlong param_1,char *param_2) {
  longlong lVar1;

  lVar1 = param_1 / 100;
  if (same_text(param_2,"gold")) {
    lVar1 = lVar1 * 3;
  }
  else if (same_text(param_2,"silver")) {
    lVar1 = lVar1 * 2;
  }
  if (9999 < param_1) {
    lVar1 = lVar1 + 50;
  }
  return lVar1;
}
//#
int cmd_split(int param_1,char **param_2) {
  int iVar1;
  int iVar2;
  char local_38 [32];

  iVar1 = (param_1 < 1) ? -1 : parse_money(param_2[0]);
  iVar2 = (param_1 < 2) ? -1 : parse_uint(param_2[1]);
  if ((iVar1 < 0) || (iVar2 < 1)) {
    printf("error: split needs an amount and a number of people\n");
    return 2;
  }
  if (iVar1 % iVar2 != 0) {
    format_money(local_38,(longlong)(iVar1 / iVar2 + 1));
    printf("%d pay %s\n",iVar1 % iVar2,local_38);
  }
  format_money(local_38,(longlong)(iVar1 / iVar2));
  printf("%d pay %s\n",iVar2 - iVar1 % iVar2,local_38);
  return 0;
}
//#
int cmd_change(int param_1,char **param_2) {
  static int DAT_140006040 [8] = {2000,1000,500,100,25,10,5,1};
  int iVar1;
  int iVar2;
  int iVar3;
  char local_38 [32];

  iVar1 = (param_1 < 1) ? -1 : parse_money(param_2[0]);
  iVar2 = (param_1 < 2) ? -1 : parse_money(param_2[1]);
  if ((iVar1 < 0) || (iVar2 < 0)) {
    printf("error: change needs the price and the money given\n");
    return 2;
  }
  iVar2 = iVar2 - iVar1;
  if (iVar2 < 0) {
    format_money(local_38,(longlong)-iVar2);
    printf("short by %s\n",local_38);
    return 0;
  }
  format_money(local_38,(longlong)iVar2);
  printf("change %s\n",local_38);
  for (iVar3 = 0; iVar3 < 8; iVar3 = iVar3 + 1) {
    iVar1 = iVar2 / DAT_140006040[iVar3];
    if (iVar1 != 0) {
      format_money(local_38,(longlong)DAT_140006040[iVar3]);
      printf("%d x %s\n",iVar1,local_38);
      iVar2 = iVar2 % DAT_140006040[iVar3];
    }
  }
  return 0;
}
//#
int cmd_points(int param_1,char **param_2) {
  int iVar1;

  iVar1 = (param_1 < 1) ? -1 : parse_money(param_2[0]);
  if (iVar1 < 0) {
    printf("error: points needs an amount\n");
    return 2;
  }
  printf("%lld points\n",loyalty_points((longlong)iVar1,(param_1 < 2) ? "" : param_2[1]));
  return 0;
}
//#
int cmd_price(int param_1,char **param_2) {
  int iVar1;
  int iVar2;
  longlong lVar3;
  longlong lVar4;

  /* price qty [member] [region] [coupon] [extra percent off] */
  iVar1 = (param_1 < 1) ? -1 : parse_money(param_2[0]);
  iVar2 = (param_1 < 2) ? -1 : parse_uint(param_2[1]);
  if ((iVar1 < 0) || (iVar2 < 0)) {
    printf("error: price needs a price and a quantity\n");
    return 2;
  }
  lVar3 = apply_discount(line_total(iVar1,iVar2),qty_discount_bp(iVar2));
  if (2 < param_1) {
    lVar3 = apply_discount(lVar3,member_bp(param_2[2]));
  }
  if (5 < param_1) {
    lVar3 = apply_discount(lVar3,max_int(parse_percent(param_2[5]),0));
  }
  if (4 < param_1) {
    lVar3 = lVar3 - coupon_value(param_2[4],lVar3);
  }
  lVar4 = add_tax(lVar3,(param_1 < 4) ? 0 : tax_rate_bp(param_2[3]));
  print_total("net",lVar3,28);
  print_total("tax",lVar4 - lVar3,28);
  print_total("total",lVar4,28);
  return 0;
}
//#
int cmd_ship(int param_1,char **param_2) {
  int iVar1;
  int iVar2;
  int iVar3;
  char local_38 [32];

  /* grams zone [length width height] */
  iVar1 = (param_1 < 1) ? -1 : parse_uint(param_2[0]);
  iVar2 = (param_1 < 2) ? -1 : parse_uint(param_2[1]);
  if ((iVar1 < 0) || (iVar2 < 1)) {
    printf("error: ship needs grams and a zone\n");
    return 2;
  }
  if (4 < param_1) {
    iVar3 = volume_weight(max_int(parse_uint(param_2[2]),0),max_int(parse_uint(param_2[3]),0),
                          max_int(parse_uint(param_2[4]),0));
    iVar1 = max_int(iVar1,iVar3);
  }
  format_money(local_38,shipping_cost(iVar1,iVar2));
  printf("%d g zone %d: %s\n",iVar1,iVar2,local_38);
  return 0;
}
//#
int cmd_receipt(int param_1,char **param_2) {
  int iVar1;
  int iVar2;
  int iVar3;
  int iVar4;
  int iVar5;
  int iVar6;
  int iVar7;
  char *pcVar8;
  char *pcVar9;
  longlong lVar10;
  longlong lVar11;
  char local_78 [32];
  char local_58 [32];

  /* [--width N] [--region R] [--member L] [--cash] name:price[:qty] ... */
  iVar1 = 40;
  iVar2 = 0;
  iVar3 = 0;
  pcVar8 = "";
  pcVar9 = "";
  iVar4 = 0;
  while ((iVar4 < param_1) && (param_2[iVar4][0] == '-')) {
    if (same_text(param_2[iVar4],"--cash")) {
      iVar2 = 1;
    }
    else if (iVar4 + 1 == param_1) {
      break;
    }
    else if (same_text(param_2[iVar4],"--width")) {
      iVar4 = iVar4 + 1;
      iVar1 = (int)parse_width(param_2[iVar4]);
    }
    else if (same_text(param_2[iVar4],"--region")) {
      iVar4 = iVar4 + 1;
      pcVar8 = param_2[iVar4];
    }
    else if (same_text(param_2[iVar4],"--member")) {
      iVar4 = iVar4 + 1;
      pcVar9 = param_2[iVar4];
    }
    else {
      break;
    }
    iVar4 = iVar4 + 1;
  }
  if ((iVar4 == param_1) || (iVar4 + 20 < param_1) || (param_2[iVar4][0] == '-')) {
    printf("error: receipt needs 1 to 20 items like apple:1.20:3\n");
    return 2;
  }
  print_center("SHOPCALC",iVar1);
  print_rule('=',iVar1);
  lVar10 = 0;
  for (; iVar4 < param_1; iVar4 = iVar4 + 1) {
    for (iVar5 = 0; (param_2[iVar4][iVar5] != '\0') && (param_2[iVar4][iVar5] != ':');
        iVar5 = iVar5 + 1) {
      if (iVar5 < 31) {
        local_78[iVar5] = param_2[iVar4][iVar5];
      }
    }
    local_78[min_int(iVar5,31)] = '\0';
    iVar6 = (param_2[iVar4][iVar5] == ':') ? parse_money(param_2[iVar4] + iVar5 + 1) : -1;
    if (iVar6 < 0) {
      printf("error: bad item %s\n",param_2[iVar4]);
      return 2;
    }
    do {
      iVar5 = iVar5 + 1;
    } while ((param_2[iVar4][iVar5] != '\0') && (param_2[iVar4][iVar5] != ':'));
    iVar7 = (param_2[iVar4][iVar5] == ':') ? max_int(parse_uint(param_2[iVar4] + iVar5 + 1),0) : 1;
    lVar11 = apply_discount(line_total(iVar6,iVar7),qty_discount_bp(iVar7));
    print_item(local_78,iVar7,lVar11,iVar1);
    lVar10 = lVar10 + lVar11;
    iVar3 = iVar3 + text_checksum(local_78);
  }
  print_rule('-',iVar1);
  lVar10 = apply_discount(lVar10,member_bp(pcVar9));
  lVar11 = add_tax(lVar10,tax_rate_bp(pcVar8));
  print_total("tax",lVar11 - lVar10,iVar1);
  if (iVar2 != 0) {
    lVar11 = round_cash(lVar11);
  }
  print_total("TOTAL",lVar11,iVar1);
  sprintf(local_58,"no. %d",receipt_number(lVar11,param_1,iVar3));
  print_center(local_58,iVar1);
  return 0;
}
//#
int main(int param_1,char **param_2) {
  if (param_1 < 2) {
    printf("shopcalc 1.4\nusage: shopcalc price|receipt|ship|split|change|points ...\n");
    return 1;
  }
  if (same_text(param_2[1],"price")) {
    return cmd_price(param_1 + -2,param_2 + 2);
  }
  if (same_text(param_2[1],"receipt")) {
    return cmd_receipt(param_1 + -2,param_2 + 2);
  }
  if (same_text(param_2[1],"ship")) {
    return cmd_ship(param_1 + -2,param_2 + 2);
  }
  if (same_text(param_2[1],"split")) {
    return cmd_split(param_1 + -2,param_2 + 2);
  }
  if (same_text(param_2[1],"change")) {
    return cmd_change(param_1 + -2,param_2 + 2);
  }
  if (same_text(param_2[1],"points")) {
    return cmd_points(param_1 + -2,param_2 + 2);
  }
  printf("error: unknown command %s\n",param_2[1]);
  return 1;
}
'''
ROUGH = {re.match(r"[\w* ]+?(\w+)\(", t.strip())[1]: t.strip() + "\n" for t in SOURCE.split("//#")}
NAMES = list(ROUGH)                      # in the order of their addresses, 40 of them
HEAD = "#include <stdio.h>\ntypedef long long longlong;\ntypedef unsigned int uint;\ntypedef unsigned char byte;\n"


def whole_c() -> str:
    """All of it as one C file that can be compiled (only for the tests)."""
    return HEAD + "".join(t.split("{", 1)[0].strip() + ";\n" for t in ROUGH.values()) + "\n".join(ROUGH.values())
