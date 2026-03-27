#!/usr/bin/env python3
import akshare as ak

# 查找科创板上市日期
for name in dir(ak):
    if 'ipo' in name.lower() or 'new' in name.lower():
        func = getattr(ak, name)
        if callable(func):
            print(f'\n检查 ak.{name}...')
            if func.__doc__:
                print(f'  说明: {func.__doc__.strip().split(chr(10))[0]}')
            
            try:
                result = func()
                if hasattr(result, 'columns'):
                    if '上市' in str(result.columns):
                        print(f'  包含上市日期!')
                        print(f'  列名: {result.columns.tolist()}')
                        if len(result) > 0:
                            # 查看是否有688开头的股票
                            code_col = result.columns[0]
                            sample = result[result[code_col].astype(str).str.startswith('688')]
                            if len(sample) > 0:
                                print(f'  找到科创板股票!')
                                print(f'  示例:\n{sample.head(3).to_string()}')
            except Exception as e:
                print(f'  失败: {e}')
