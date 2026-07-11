declare module 'papaparse' {
    export interface ParseResult<T> {
        data: T[];
        errors: any[];
        meta: any;
    }

    export function parse<T = any>(input: string | File, config?: any): ParseResult<T>;

    const Papa: {
        parse: typeof parse;
    };

    export default Papa;
}
